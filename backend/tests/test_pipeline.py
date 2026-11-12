import os
from unittest.mock import MagicMock
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import Job, Attempt
from app.agent.pipeline import run_pipeline


@pytest.fixture
def in_memory_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


def test_pipeline_retry_logic_fails_twice_succeeds_on_attempt_3(in_memory_db, tmp_path, monkeypatch):
    db = in_memory_db

    # Create job in database
    job_id = "job-retry-test-123"
    job = Job(
        id=job_id,
        repo_url="https://github.com/pallets/flask",
        status="queued",
        logs="",
    )
    db.add(job)
    db.commit()

    # Mock clone_repo so we don't actually hit the network
    def mock_clone(url, target_dir, timeout=60):
        os.makedirs(target_dir, exist_ok=True)
        # Create a Python repo marker
        with open(os.path.join(target_dir, "requirements.txt"), "w") as f:
            f.write("flask==3.0.0\n")
        with open(os.path.join(target_dir, "app.py"), "w") as f:
            f.write("print('flask app')\n")

    monkeypatch.setattr("app.agent.pipeline.clone_repo", mock_clone)

    # Builder mock that fails twice then succeeds
    builder_call_count = 0

    def mock_builder(repo_dir, jid, log_fn=None, timeout_seconds=600):
        nonlocal builder_call_count
        builder_call_count += 1
        if builder_call_count == 1:
            if log_fn:
                log_fn("Step 1 failed: pip install error")
            return False, "Error: pip install error"
        elif builder_call_count == 2:
            if log_fn:
                log_fn("Step 2 failed: gcc compile error")
            return False, "Error: gcc compile error"
        else:
            if log_fn:
                log_fn("Build completed successfully")
            return True, None

    # LLM mocks
    def mock_llm_gen(context, stack):
        return {
            "dockerfile": "FROM python:3.12-slim\nRUN pip install -r requirements.txt\nCMD python app.py",
            "port": 5000,
            "notes": "Initial attempt",
        }

    def mock_llm_fix(context, stack, prev_df, error_tail):
        return {
            "dockerfile": f"{prev_df}\n# fixed for {error_tail}",
            "port": 5000,
            "notes": f"Fixing {error_tail[:20]}",
        }

    # Checks mocks
    def mock_smoke(tag):
        return "Container status: running\nLast 10 log lines:\nready"

    def mock_trivy(tag):
        return "0", "1", "Vulnerabilities found: Critical=0, High=1"

    # Mock docker client for image size
    mock_docker_client = MagicMock()
    mock_image = MagicMock()
    mock_image.attrs = {"Size": 100 * 1024 * 1024}  # 100 MB
    mock_docker_client.images.get.return_value = mock_image

    # Run the pipeline
    run_pipeline(
        job_id=job_id,
        db=db,
        builder_fn=mock_builder,
        llm_generate_fn=mock_llm_gen,
        llm_fix_fn=mock_llm_fix,
        checks_smoke_fn=mock_smoke,
        checks_trivy_fn=mock_trivy,
        docker_client=mock_docker_client,
    )

    # Refresh job state
    db.refresh(job)

    # Verification assertions
    assert job.status == "success"
    assert job.attempts_used == 3
    assert job.stack == "python"
    assert job.final_dockerfile is not None
    assert "FROM python:3.12-slim" in job.final_dockerfile
    assert job.image_size_mb == 100.0
    assert job.vuln_critical == "0"
    assert job.vuln_high == "1"
    assert "Container status: running" in job.smoke_test
    assert job.error is None
    assert builder_call_count == 3

    # Check Attempt records
    attempts = db.query(Attempt).filter(Attempt.job_id == job_id).order_by(Attempt.number).all()
    assert len(attempts) == 3
    assert attempts[0].number == 1
    assert attempts[0].build_ok is False
    assert "pip install error" in attempts[0].error_tail

    assert attempts[1].number == 2
    assert attempts[1].build_ok is False
    assert "gcc compile error" in attempts[1].error_tail

    assert attempts[2].number == 3
    assert attempts[2].build_ok is True
    assert attempts[2].error_tail is None
