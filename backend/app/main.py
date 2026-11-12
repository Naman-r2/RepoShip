from datetime import datetime, timezone
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import Base, engine, SessionLocal
from app.models import Job
from app.routes import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create all tables on startup (no Alembic per specifications)
    Base.metadata.create_all(bind=engine)
    with engine.connect() as conn:
        from sqlalchemy import text
        try:
            conn.execute(text("ALTER TABLE jobs ADD COLUMN image_removed BOOLEAN DEFAULT 0"))
            conn.commit()
        except Exception:
            pass
    # Recover any stale running/queued jobs left from past crashed/restarted processes
    db = SessionLocal()
    try:
        stale_jobs = db.query(Job).filter(Job.status.in_(["running", "queued"])).all()
        for j in stale_jobs:
            j.status = "failed"
            j.error = "Job interrupted: backend worker was stopped or restarted."
            j.finished_at = datetime.now(timezone.utc)
            timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            old_logs = j.logs or ""
            j.logs = old_logs + f"\n[{timestamp}] Job marked as failed because backend was restarted."
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()
    yield


app = FastAPI(
    title="RepoShip API",
    description="Autonomous Dockerfile generation, build, test, and scan platform.",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins + ["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        reload_dirs=["app"],
        reload_excludes=["workspace*", "*.db", "repoship.db"],
    )
