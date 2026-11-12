from datetime import datetime
from typing import Optional, List, Union
from pydantic import BaseModel, ConfigDict, Field


class JobCreate(BaseModel):
    """Payload for initiating a new build job."""
    repo_url: str = Field(..., description="Public GitHub repository URL")


class AttemptResponse(BaseModel):
    """Detailed response for a Dockerfile build attempt."""
    id: int
    job_id: str
    number: int
    dockerfile: str
    build_ok: Optional[bool] = None
    error_tail: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class JobResponse(BaseModel):
    """Detailed response for a Job."""
    id: str
    repo_url: str
    status: str
    stack: Optional[str] = None
    attempts_used: int = 0
    final_dockerfile: Optional[str] = None
    logs: Optional[str] = ""
    image_size_mb: Optional[float] = None
    build_seconds: Optional[float] = None
    vuln_critical: Optional[Union[str, int]] = None
    vuln_high: Optional[Union[str, int]] = None
    smoke_test: Optional[str] = None
    error: Optional[str] = None
    image_removed: Optional[bool] = False
    created_at: datetime
    finished_at: Optional[datetime] = None
    attempts: List[AttemptResponse] = []

    model_config = ConfigDict(from_attributes=True)
