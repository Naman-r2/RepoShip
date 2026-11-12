import threading
import uuid
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.db import get_db
from app.models import Job
from app.schemas import JobCreate, JobResponse
from app.agent.scanner import validate_github_url

router = APIRouter(prefix="/api")


@router.get("/health")
def health_check():
    """Health check endpoint."""
    return {"status": "ok"}


@router.post("/jobs", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
def create_job(payload: JobCreate, db: Session = Depends(get_db)):
    """Validates URL, creates a job in database, launches agent pipeline thread, and returns the job."""
    url = payload.repo_url.strip()
    if not validate_github_url(url):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid GitHub repository URL. Must be in format https://github.com/<owner>/<repo>",
        )

    job_id = str(uuid.uuid4())
    job = Job(
        id=job_id,
        repo_url=url,
        status="queued",
        logs=f"Job queued for repository: {url}\n",
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    # Import lazily to prevent circular imports
    from app.agent.pipeline import run_pipeline_thread

    # Launch background agent thread
    thread = threading.Thread(
        target=run_pipeline_thread,
        args=(job_id,),
        name=f"agent-pipeline-{job_id}",
        daemon=True,
    )
    thread.start()

    return job


@router.get("/jobs", response_model=List[JobResponse])
def list_jobs(db: Session = Depends(get_db)):
    """Returns list of recent jobs, newest first."""
    jobs = db.query(Job).order_by(desc(Job.created_at)).limit(50).all()
    return jobs


@router.get("/jobs/{job_id}", response_model=JobResponse)
def get_job(job_id: str, db: Session = Depends(get_db)):
    """Retrieves a single job with all its attempts."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job with ID {job_id} not found",
        )
    return job


@router.delete("/jobs/{job_id}/container")
def delete_job_container(job_id: str, db: Session = Depends(get_db)):
    """Stops/removes any running containers and deletes the Docker image for this job."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job with ID {job_id} not found",
        )

    tag = f"reposhipp/{job.id.lower()}"
    containers_removed = 0
    image_removed = False
    details = []

    try:
        import docker
        client = docker.from_env()

        # 1. Stop and remove any matching containers
        try:
            for c in client.containers.list(all=True):
                c_image_tags = getattr(c.image, "tags", []) or []
                c_image_name = c.attrs.get("Config", {}).get("Image", "")
                if tag in c_image_tags or tag in c_image_name or job.id.lower() in c.name.lower():
                    try:
                        c.stop(timeout=3)
                    except Exception:
                        pass
                    try:
                        c.remove(force=True)
                        containers_removed += 1
                        details.append(f"Removed container {c.short_id} ({c.name})")
                    except Exception as e:
                        details.append(f"Failed to remove container {c.short_id}: {e}")
        except Exception as e:
            details.append(f"Container inspection note: {e}")

        # 2. Remove the Docker image
        try:
            client.images.remove(image=tag, force=True)
            image_removed = True
            details.append(f"Removed Docker image {tag}")
        except docker.errors.ImageNotFound:
            image_removed = True
            details.append(f"Image {tag} already removed or not found")
        except Exception as e:
            details.append(f"Image removal error: {e}")

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Docker communication error: {e}",
        )

    job.image_removed = True
    db.commit()

    return {
        "ok": True,
        "containers_removed": containers_removed,
        "image_removed": image_removed,
        "details": details,
        "message": f"Cleaned up container(s) and image for job {job_id}",
    }
