import os
import shutil
import stat
import time
from datetime import datetime, timezone
from typing import Optional, Callable
import docker
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.models import Job, Attempt
from app.agent.scanner import (
    clone_repo,
    detect_stack,
    handle_existing_dockerfile,
    build_llm_context,
)
from app.agent.llm import generate_dockerfile, fix_dockerfile
from app.agent.builder import build_image
from app.agent.checks import run_smoke_test, run_trivy_scan


def _remove_readonly(func, path, excinfo):
    """Error handler for shutil.rmtree to remove read-only files on Windows."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception:
        pass


def safe_cleanup_workspace(path: str):
    """Safely removes workspace directory handling Windows permissions."""
    if os.path.exists(path):
        try:
            shutil.rmtree(path, onerror=_remove_readonly)
        except Exception:
            try:
                shutil.rmtree(path, ignore_errors=True)
            except Exception:
                pass


def run_pipeline(
    job_id: str,
    db: Session,
    builder_fn: Optional[Callable] = None,
    llm_generate_fn: Optional[Callable] = None,
    llm_fix_fn: Optional[Callable] = None,
    checks_smoke_fn: Optional[Callable] = None,
    checks_trivy_fn: Optional[Callable] = None,
    docker_client: Optional[docker.DockerClient] = None,
):
    """Executes the full RepoShip agent pipeline for a job."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        return

    def append_log(message: str):
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        log_entry = f"[{timestamp}] {message.rstrip()}\n"
        job.logs = (job.logs or "") + log_entry
        try:
            db.commit()
        except Exception:
            db.rollback()

    workspace_base = os.path.abspath(settings.workspace_dir)
    job_workspace = os.path.join(workspace_base, job_id)
    repo_dir = os.path.join(job_workspace, "repo")

    # Functions allowing dependency injection for testing
    do_build = builder_fn or build_image
    do_llm_gen = llm_generate_fn or generate_dockerfile
    do_llm_fix = llm_fix_fn or fix_dockerfile
    do_smoke = checks_smoke_fn or run_smoke_test
    do_trivy = checks_trivy_fn or run_trivy_scan

    try:
        job.status = "running"
        db.commit()
        append_log("Starting RepoShip agent pipeline...")

        # 1. Clone & Scan
        append_log(f"Cloning {job.repo_url} shallowly into workspace...")
        clone_repo(job.repo_url, repo_dir)
        append_log("Repository successfully cloned.")

        stack = detect_stack(repo_dir)
        job.stack = stack
        db.commit()
        append_log(f"Stack detected: {stack.upper()}")

        # Handle existing Dockerfile
        handle_existing_dockerfile(repo_dir, log_fn=append_log)

        # Collect LLM context
        append_log("Collecting repository file tree and entry point contexts...")
        repo_context = build_llm_context(repo_dir, stack)

        # 2 & 3. Build & Retry loop (max 3 attempts)
        tag = f"reposhipp/{job_id.lower()}"
        attempts_used = 0
        success = False
        current_dockerfile = None
        last_error_tail = None
        build_start_time = time.time()

        while attempts_used < 3 and not success:
            attempts_used += 1
            job.attempts_used = attempts_used
            db.commit()

            append_log(f"--- Attempt {attempts_used} of 3 ---")

            if attempts_used == 1:
                append_log(f"Calling Groq LLM ({settings.groq_model}) to generate production Dockerfile...")
                try:
                    llm_output = do_llm_gen(repo_context, stack, log_fn=append_log)
                except TypeError:
                    llm_output = do_llm_gen(repo_context, stack)
                append_log("Received Dockerfile proposal from Groq.")
            else:
                append_log(f"Calling Groq LLM ({settings.groq_model}) to fix Dockerfile based on build errors...")
                try:
                    llm_output = do_llm_fix(
                        repo_context,
                        stack,
                        current_dockerfile,
                        last_error_tail or "Build failed with unspecified error",
                        log_fn=append_log,
                    )
                except TypeError:
                    llm_output = do_llm_fix(
                        repo_context,
                        stack,
                        current_dockerfile,
                        last_error_tail or "Build failed with unspecified error",
                    )
                append_log("Received corrected Dockerfile from Groq.")

            current_dockerfile = llm_output.get("dockerfile", "")
            notes = llm_output.get("notes", "")
            if notes:
                append_log(f"LLM Notes: {notes}")

            # Write Dockerfile to repo folder
            dockerfile_path = os.path.join(repo_dir, "Dockerfile")
            with open(dockerfile_path, "w", encoding="utf-8") as df_file:
                df_file.write(current_dockerfile)

            # Record Attempt in DB with build_ok=None (in progress)
            attempt_record = Attempt(
                job_id=job.id,
                number=attempts_used,
                dockerfile=current_dockerfile,
                build_ok=None,
            )
            db.add(attempt_record)
            db.commit()

            # Execute build
            append_log(f"Initiating Docker build for {tag}...")
            build_ok, error_tail = do_build(repo_dir, job.id, log_fn=append_log)

            attempt_record.build_ok = build_ok
            attempt_record.error_tail = error_tail
            db.commit()

            if build_ok:
                success = True
                job.final_dockerfile = current_dockerfile
                db.commit()
                append_log(f"Attempt {attempts_used} build SUCCEEDED.")
                break
            else:
                last_error_tail = error_tail or "Unknown build error"
                append_log(f"Attempt {attempts_used} build FAILED.")
                if attempts_used < 3:
                    append_log("Preparing to retry with error feedback...")

        # 4 & 5. Outcome
        if success:
            job.build_seconds = round(time.time() - build_start_time, 2)
            append_log(f"Total build time: {job.build_seconds}s")

            # Measure image size
            try:
                client = docker_client or docker.from_env()
                image = client.images.get(tag)
                size_mb = round(image.attrs.get("Size", 0) / (1024 * 1024), 2)
                job.image_size_mb = size_mb
                append_log(f"Built image size: {size_mb} MB")
            except Exception as e:
                append_log(f"Note: Could not inspect image size: {e}")

            # Run checks
            append_log("Running smoke test (running container for 6s)...")
            smoke_result = do_smoke(tag)
            job.smoke_test = smoke_result
            append_log(f"Smoke test result:\n{smoke_result}")

            append_log("Running security scan...")
            v_crit, v_high, v_summary = do_trivy(tag)
            job.vuln_critical = v_crit
            job.vuln_high = v_high
            append_log(f"Security scan result: {v_summary}")

            job.status = "success"
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
            append_log("Job completed successfully!")

        else:
            job.status = "failed"
            job.error = last_error_tail or "Build failed after 3 attempts"
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
            append_log(f"Job failed after {attempts_used} attempts. Error:\n{job.error}")

    except Exception as e:
        job.status = "failed"
        job.error = str(e)
        job.finished_at = datetime.now(timezone.utc)
        append_log(f"Fatal pipeline exception: {e}")
        # Ensure any in-flight attempt record is not left as null/in-progress
        try:
            for att in job.attempts:
                if att.build_ok is None:
                    att.build_ok = False
                    att.error_tail = att.error_tail or str(e)
        except Exception:
            pass
        db.commit()

    finally:
        # Always clean up the workspace folder at the end
        safe_cleanup_workspace(job_workspace)


def run_pipeline_thread(job_id: str):
    """Entry point for background thread: opens its own DB session."""
    db = SessionLocal()
    try:
        run_pipeline(job_id, db)
    finally:
        db.close()
