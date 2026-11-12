import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, Float, Text, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from app.db import Base


class Job(Base):
    """Represents a Docker build job triggered for a GitHub repository."""
    __tablename__ = "jobs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    repo_url = Column(String(500), nullable=False)
    status = Column(String(50), nullable=False, default="queued")  # queued, running, success, failed
    stack = Column(String(50), nullable=True)  # python, node
    attempts_used = Column(Integer, default=0)
    final_dockerfile = Column(Text, nullable=True)
    logs = Column(Text, default="")
    image_size_mb = Column(Float, nullable=True)
    build_seconds = Column(Float, nullable=True)
    vuln_critical = Column(String(100), nullable=True)
    vuln_high = Column(String(100), nullable=True)
    smoke_test = Column(Text, nullable=True)
    error = Column(Text, nullable=True)
    image_removed = Column(Boolean, default=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    finished_at = Column(DateTime, nullable=True)

    attempts = relationship(
        "Attempt",
        back_populates="job",
        cascade="all, delete-orphan",
        order_by="Attempt.number",
    )


class Attempt(Base):
    """Represents an individual Dockerfile build attempt within a job."""
    __tablename__ = "attempts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    job_id = Column(String(36), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    number = Column(Integer, nullable=False)
    dockerfile = Column(Text, nullable=False)
    build_ok = Column(Boolean, nullable=True, default=None)
    error_tail = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    job = relationship("Job", back_populates="attempts")
