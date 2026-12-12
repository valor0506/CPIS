"""Relational persistence for CPIS resumes and job applications.

Provides an abstract repository interface and a SQLite implementation so
ingested resumes, cached extraction results, and tracked job applications
persist across refreshes and restarts.
"""

from abc import ABC, abstractmethod
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional
import uuid

from src.core.config.config import get_settings
from src.core.logger.logger import setup_logger
from src.models.schemas.schemas import (
    ApplicationStatus,
    CompanyResearchBrief,
    JobApplicationRecord,
    ResumeSchema,
    RoleFitAnalysis,
)

logger = setup_logger("application_store")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class BaseApplicationStore(ABC):
    """Abstract repository interface for CPIS resumes and application tracking."""

    @abstractmethod
    def save_resume(
        self,
        sha256: str,
        filename: str,
        content_text: str,
        file_size_bytes: Optional[int] = None,
        page_count: Optional[int] = None,
        total_chunks: Optional[int] = None,
        extracted_data: Optional[ResumeSchema] = None,
    ) -> None:
        """Upsert a parsed resume record."""

    @abstractmethod
    def update_resume_extraction(self, sha256: str, extracted_data: ResumeSchema) -> None:
        """Store or update the structured ResumeSchema for an existing resume."""

    @abstractmethod
    def get_resume(self, sha256: str) -> Optional[Dict[str, Any]]:
        """Fetch a resume record by SHA-256."""

    @abstractmethod
    def create_application(
        self,
        resume_sha256: str,
        company: str,
        role_title: str,
        job_url: Optional[str] = None,
        job_description: str = "",
        status: ApplicationStatus = "researching",
        fit_analysis: Optional[RoleFitAnalysis] = None,
        research_brief: Optional[CompanyResearchBrief] = None,
        notes: str = "",
    ) -> JobApplicationRecord:
        """Create and persist a new tracked job application."""

    @abstractmethod
    def list_applications(
        self,
        status: Optional[ApplicationStatus] = None,
        resume_sha256: Optional[str] = None,
    ) -> List[JobApplicationRecord]:
        """List tracked applications, newest first."""

    @abstractmethod
    def get_application(self, app_id: str) -> Optional[JobApplicationRecord]:
        """Fetch a single tracked application by ID."""

    @abstractmethod
    def update_application(
        self,
        app_id: str,
        status: Optional[ApplicationStatus] = None,
        notes: Optional[str] = None,
        sheets_synced: Optional[bool] = None,
    ) -> Optional[JobApplicationRecord]:
        """Update status, notes, or sync flag of an application."""

    @abstractmethod
    def delete_application(self, app_id: str) -> bool:
        """Delete a tracked application by ID."""


class SQLiteApplicationStore(BaseApplicationStore):
    """SQLite-backed implementation of BaseApplicationStore."""

    def __init__(self, db_path: Optional[str] = None, settings=None) -> None:
        self.settings = settings or get_settings()
        self.db_path = db_path or self.settings.APP_DB_PATH
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS resumes (
                    sha256 TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    content_text TEXT NOT NULL,
                    file_size_bytes INTEGER,
                    page_count INTEGER,
                    total_chunks INTEGER,
                    extracted_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS applications (
                    id TEXT PRIMARY KEY,
                    resume_sha256 TEXT NOT NULL,
                    company TEXT NOT NULL,
                    role_title TEXT NOT NULL,
                    job_url TEXT,
                    job_description TEXT NOT NULL,
                    status TEXT NOT NULL,
                    fit_analysis_json TEXT,
                    research_brief_json TEXT,
                    notes TEXT NOT NULL DEFAULT '',
                    sheets_synced INTEGER NOT NULL DEFAULT 0,
                    applied_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def save_resume(
        self,
        sha256: str,
        filename: str,
        content_text: str,
        file_size_bytes: Optional[int] = None,
        page_count: Optional[int] = None,
        total_chunks: Optional[int] = None,
        extracted_data: Optional[ResumeSchema] = None,
    ) -> None:
        now = _utc_now()
        extracted_json = extracted_data.model_dump_json() if extracted_data else None
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO resumes (
                    sha256, filename, content_text, file_size_bytes,
                    page_count, total_chunks, extracted_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(sha256) DO UPDATE SET
                    filename = excluded.filename,
                    content_text = excluded.content_text,
                    file_size_bytes = COALESCE(excluded.file_size_bytes, resumes.file_size_bytes),
                    page_count = COALESCE(excluded.page_count, resumes.page_count),
                    total_chunks = COALESCE(excluded.total_chunks, resumes.total_chunks),
                    extracted_json = COALESCE(excluded.extracted_json, resumes.extracted_json),
                    updated_at = excluded.updated_at
                """,
                (
                    sha256,
                    filename,
                    content_text,
                    file_size_bytes,
                    page_count,
                    total_chunks,
                    extracted_json,
                    now,
                    now,
                ),
            )
            conn.commit()

    def update_resume_extraction(self, sha256: str, extracted_data: ResumeSchema) -> None:
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE resumes
                SET extracted_json = ?, updated_at = ?
                WHERE sha256 = ?
                """,
                (extracted_data.model_dump_json(), now, sha256),
            )
            conn.commit()

    def get_resume(self, sha256: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM resumes WHERE sha256 = ?",
                (sha256,),
            ).fetchone()
        if not row:
            return None

        extracted_data = None
        if row["extracted_json"]:
            extracted_data = json.loads(row["extracted_json"])

        return {
            "sha256": row["sha256"],
            "filename": row["filename"],
            "content_text": row["content_text"],
            "file_size_bytes": row["file_size_bytes"],
            "page_count": row["page_count"],
            "total_chunks": row["total_chunks"],
            "extracted_data": extracted_data,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _row_to_record(self, row: sqlite3.Row) -> JobApplicationRecord:
        fit = (
            RoleFitAnalysis.model_validate_json(row["fit_analysis_json"])
            if row["fit_analysis_json"]
            else None
        )
        brief = (
            CompanyResearchBrief.model_validate_json(row["research_brief_json"])
            if row["research_brief_json"]
            else None
        )
        return JobApplicationRecord(
            id=row["id"],
            resume_sha256=row["resume_sha256"],
            company=row["company"],
            role_title=row["role_title"],
            job_url=row["job_url"],
            job_description=row["job_description"],
            status=row["status"],
            fit_analysis=fit,
            research_brief=brief,
            notes=row["notes"],
            sheets_synced=bool(row["sheets_synced"]),
            applied_at=row["applied_at"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def create_application(
        self,
        resume_sha256: str,
        company: str,
        role_title: str,
        job_url: Optional[str] = None,
        job_description: str = "",
        status: ApplicationStatus = "researching",
        fit_analysis: Optional[RoleFitAnalysis] = None,
        research_brief: Optional[CompanyResearchBrief] = None,
        notes: str = "",
    ) -> JobApplicationRecord:
        app_id = uuid.uuid4().hex[:12]
        now = _utc_now()
        applied_at = now if status == "applied" else None

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO applications (
                    id, resume_sha256, company, role_title, job_url, job_description,
                    status, fit_analysis_json, research_brief_json, notes,
                    sheets_synced, applied_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    app_id,
                    resume_sha256,
                    company,
                    role_title,
                    job_url,
                    job_description,
                    status,
                    fit_analysis.model_dump_json() if fit_analysis else None,
                    research_brief.model_dump_json() if research_brief else None,
                    notes,
                    0,
                    applied_at,
                    now,
                    now,
                ),
            )
            conn.commit()

        record = self.get_application(app_id)
        assert record is not None
        return record

    def list_applications(
        self,
        status: Optional[ApplicationStatus] = None,
        resume_sha256: Optional[str] = None,
    ) -> List[JobApplicationRecord]:
        clauses: List[str] = []
        params: List[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if resume_sha256:
            clauses.append("resume_sha256 = ?")
            params.append(resume_sha256)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = f"SELECT * FROM applications {where_sql} ORDER BY updated_at DESC"

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._row_to_record(row) for row in rows]

    def get_application(self, app_id: str) -> Optional[JobApplicationRecord]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM applications WHERE id = ?",
                (app_id,),
            ).fetchone()
        return self._row_to_record(row) if row else None

    def update_application(
        self,
        app_id: str,
        status: Optional[ApplicationStatus] = None,
        notes: Optional[str] = None,
        sheets_synced: Optional[bool] = None,
    ) -> Optional[JobApplicationRecord]:
        existing = self.get_application(app_id)
        if not existing:
            return None

        now = _utc_now()
        new_status = status if status is not None else existing.status
        new_notes = notes if notes is not None else existing.notes
        new_synced = sheets_synced if sheets_synced is not None else existing.sheets_synced
        new_applied_at = existing.applied_at
        if new_status == "applied" and not new_applied_at:
            new_applied_at = now

        with self._connect() as conn:
            conn.execute(
                """
                UPDATE applications
                SET status = ?, notes = ?, sheets_synced = ?, applied_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_status, new_notes, int(new_synced), new_applied_at, now, app_id),
            )
            conn.commit()

        return self.get_application(app_id)

    def delete_application(self, app_id: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM applications WHERE id = ?", (app_id,))
            conn.commit()
            return cursor.rowcount > 0
