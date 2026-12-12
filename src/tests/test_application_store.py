"""Unit tests for SQLiteApplicationStore."""

import shutil
import tempfile
from pathlib import Path

import pytest

from src.models.schemas.schemas import (
    CompanyResearchBrief,
    PersonalInfo,
    ResearchSource,
    ResumeSchema,
    RoleFitAnalysis,
)
from src.storage.application_store import SQLiteApplicationStore


@pytest.fixture
def store():
    temp_dir = tempfile.mkdtemp()
    db_path = str(Path(temp_dir) / "test_cpis.db")
    yield SQLiteApplicationStore(db_path=db_path)
    shutil.rmtree(temp_dir, ignore_errors=True)


def test_save_and_get_resume_with_extraction(store):
    store.save_resume(
        sha256="sha_123",
        filename="resume.pdf",
        content_text="Jane Doe Python FastAPI",
        file_size_bytes=1024,
        page_count=1,
        total_chunks=2,
    )
    resume = store.get_resume("sha_123")
    assert resume is not None
    assert resume["filename"] == "resume.pdf"
    assert resume["extracted_data"] is None

    extracted = ResumeSchema(
        personal_info=PersonalInfo(name="Jane Doe", email="jane@example.com"),
        skills=["Python", "FastAPI"],
    )
    store.update_resume_extraction("sha_123", extracted)
    updated = store.get_resume("sha_123")
    assert updated["extracted_data"]["personal_info"]["name"] == "Jane Doe"
    assert "FastAPI" in updated["extracted_data"]["skills"]


def test_application_crud_and_applied_timestamp(store):
    fit = RoleFitAnalysis(
        fit_score=0.84,
        matching_skills=["Python"],
        missing_skills=["Kubernetes"],
        tailoring_tips=["Highlight FastAPI throughput metrics."],
        summary="Strong backend alignment.",
    )
    brief = CompanyResearchBrief(
        company="Stripe",
        role_title="Backend Engineer",
        salary_estimate="$180k - $220k",
        interview_difficulty="Hard",
        interview_rounds=["Phone Screen", "Coding", "System Design"],
        likely_questions=["Design an idempotent payment API."],
        prep_plan=["Review distributed transactions and Kubernetes basics."],
        sources=[ResearchSource(title="Levels.fyi", url="https://levels.fyi")],
    )

    created = store.create_application(
        resume_sha256="sha_123",
        company="Stripe",
        role_title="Backend Engineer",
        job_url="https://stripe.com/jobs/1",
        job_description="Build resilient payment APIs.",
        status="researching",
        fit_analysis=fit,
        research_brief=brief,
    )
    assert created.status == "researching"
    assert created.applied_at is None
    assert created.fit_analysis.fit_score == 0.84
    assert created.research_brief.company == "Stripe"

    # Transition to applied sets applied_at timestamp
    updated = store.update_application(created.id, status="applied", notes="Applied via referral", sheets_synced=True)
    assert updated is not None
    assert updated.status == "applied"
    assert updated.applied_at is not None
    assert updated.notes == "Applied via referral"
    assert updated.sheets_synced is True

    # Filter list
    applied_list = store.list_applications(status="applied")
    assert len(applied_list) == 1
    assert applied_list[0].id == created.id

    # Delete
    assert store.delete_application(created.id) is True
    assert store.get_application(created.id) is None
