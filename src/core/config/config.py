"""Configuration management for CPIS.

This module loads environment variables, validates them using Pydantic,
and provides a unified configuration settings object.
"""

import os
from typing import Optional
from pathlib import Path
from pydantic import BaseModel, Field, ValidationError, ConfigDict
from dotenv import load_dotenv

from src.core.exceptions.exceptions import ConfigException

# Load environment variables from .env file if it exists
load_dotenv()


class Settings(BaseModel):
    """Application settings and configuration validation model."""

    APP_NAME: str = Field(default="Career Pipeline Intelligence System")
    APP_ENV: str = Field(default="development")

    # Logging config
    LOG_LEVEL: str = Field(default="INFO")
    LOG_FILE_PATH: Optional[str] = Field(default="logs/cpis.log")

    # Storage and Vector DB configuration
    VECTOR_DB_PATH: str = Field(default="data/chroma")
    APP_DB_PATH: str = Field(default="data/cpis.db")
    JOBS_COLLECTION_NAME: str = Field(default="jobs")

    # Ingestion constraints
    FILE_UPLOAD_MAX_SIZE_MB: int = Field(default=10)
    MAX_REVISION_COUNT: int = Field(default=3)

    # API Keys & Third-party integrations
    GEMINI_API_KEY: Optional[str] = Field(default=None)
    GEMINI_MODEL: str = Field(default="gemini-2.5-flash")
    EMBEDDING_PROVIDER: str = Field(default="local")
    GEMINI_EMBEDDING_MODEL: str = Field(default="gemini-embedding-001")
    GOOGLE_SHEETS_SPREADSHEET_ID: Optional[str] = Field(default=None)
    GOOGLE_SHEETS_TAB_NAME: str = Field(default="Applications")
    GOOGLE_APPLICATION_CREDENTIALS: Optional[str] = Field(default=None)
    ALLOWED_ORIGINS: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    model_config = ConfigDict(frozen=True, extra="ignore")


_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """Initialize and return the cached application settings.

    Raises:
        ConfigException: If environment validation fails.
    """
    global _settings
    if _settings is None:
        try:
            # Re-read environment variables to ensure any runtime additions are captured
            settings_data = {
                "APP_NAME": os.getenv("APP_NAME", "Career Pipeline Intelligence System"),
                "APP_ENV": os.getenv("APP_ENV", "development"),
                "LOG_LEVEL": os.getenv("LOG_LEVEL", "INFO"),
                "LOG_FILE_PATH": os.getenv("LOG_FILE_PATH", "logs/cpis.log"),
                "VECTOR_DB_PATH": os.getenv("VECTOR_DB_PATH", "data/chroma"),
                "APP_DB_PATH": os.getenv("APP_DB_PATH", "data/cpis.db"),
                "JOBS_COLLECTION_NAME": os.getenv("JOBS_COLLECTION_NAME", "jobs"),
                "FILE_UPLOAD_MAX_SIZE_MB": int(os.getenv("FILE_UPLOAD_MAX_SIZE_MB", "10")),
                "MAX_REVISION_COUNT": int(os.getenv("MAX_REVISION_COUNT", "3")),
                "GEMINI_API_KEY": os.getenv("GEMINI_API_KEY"),
                "GEMINI_MODEL": os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
                "EMBEDDING_PROVIDER": os.getenv("EMBEDDING_PROVIDER", "local").lower(),
                "GEMINI_EMBEDDING_MODEL": os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001"),
                "GOOGLE_SHEETS_SPREADSHEET_ID": os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID"),
                "GOOGLE_SHEETS_TAB_NAME": os.getenv("GOOGLE_SHEETS_TAB_NAME", "Applications"),
                "GOOGLE_APPLICATION_CREDENTIALS": os.getenv("GOOGLE_APPLICATION_CREDENTIALS"),
                "ALLOWED_ORIGINS": os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"),
            }
            _settings = Settings(**settings_data)
        except ValidationError as e:
            raise ConfigException(f"Configuration validation failed: {str(e)}", original_exception=e)
        except ValueError as e:
            raise ConfigException(f"Invalid value type in environment variables: {str(e)}", original_exception=e)
    return _settings


def reset_settings() -> None:
    """Reset the configuration singleton cache. Useful for unit testing."""
    global _settings
    _settings = None
