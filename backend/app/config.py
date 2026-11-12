import os
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ROOT_DIR = os.path.dirname(_BACKEND_DIR)
_DEFAULT_DB_PATH = os.path.join(_BACKEND_DIR, "repoship.db").replace("\\", "/")
_DEFAULT_WORKSPACE = os.path.join(_ROOT_DIR, "workspace")


class Settings(BaseSettings):
    """Application settings loaded from environment or .env file."""
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    database_url: str = f"sqlite:///{_DEFAULT_DB_PATH}"
    workspace_dir: str = _DEFAULT_WORKSPACE
    cors_origins: List[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    model_config = SettingsConfigDict(
        env_file=os.path.join(_BACKEND_DIR, ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
