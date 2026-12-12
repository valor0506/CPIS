"""Integration tests for the CPIS FastAPI server endpoints."""

import shutil
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.server import app
from src.core.config.config import Settings, reset_settings
from src.core.exceptions.exceptions import AgentException
from src.models.schemas.schemas import (
    Document,
    DocumentChunk,
    DocumentMetadata,
    JobMatchResult,
    PersonalInfo,
    ResumeSchema,
)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def temp_vector_env(monkeypatch):
    temp_dir = tempfile.mkdtemp()
    monkeypatch.setenv("VECTOR_DB_PATH", str(Path(temp_dir) / "chroma"))
    monkeypatch.setenv("APP_DB_PATH", str(Path(temp_dir) / "cpis.db"))
    monkeypatch.setenv("GEMINI_API_KEY", "")
    reset_settings()
    yield temp_dir
    reset_settings()
    shutil.rmtree(temp_dir, ignore_errors=True)


def test_health_endpoint(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "healthy"
    assert len(body["phases_active"]) >= 3


def test_upload_resume_rejects_non_pdf(client):
    res = client.post(
        "/api/upload-resume",
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert res.status_code == 400
    assert "Only PDF files" in res.json()["detail"]


def test_upload_resume_rejects_fake_pdf_magic_bytes(client, temp_vector_env):
    res = client.post(
        "/api/upload-resume",
        files={"file": ("fake.pdf", b"NOT_A_PDF_HEADER", "application/pdf")},
    )
    assert res.status_code == 400
    assert "Invalid" in res.json()["detail"] or "magic" in res.json()["detail"].lower() or "header" in res.json()["detail"].lower()


def test_upload_and_document_fetch_and_vector_preview(client, temp_vector_env):
    doc_meta = DocumentMetadata(
        source_path="resume.pdf",
        file_size_bytes=256,
        page_count=1,
        sha256="abc123sha256",
    )
    cleaned_doc = Document(
        content="Jane Doe Python FastAPI LangGraph engineer with ChromaDB experience.",
        metadata=doc_meta,
    )
    chunk = DocumentChunk(
        id="abc123sha256_chunk_0",
        text=cleaned_doc.content,
        metadata={"sha256": "abc123sha256", "chunk_index": 0, "source_path": "resume.pdf"},
    )

    # Seed real ChromaVectorStore via IngestionPipeline mock for loader/parser/chunker
    from src.storage.vector_store import ChromaVectorStore

    store = ChromaVectorStore(
        collection_name="cpis_documents",
        settings=Settings(VECTOR_DB_PATH=str(Path(temp_vector_env) / "chroma"), GEMINI_API_KEY=None),
    )
    store.add_chunks([chunk])

    with patch("src.api.server.IngestionPipeline") as mock_pipeline_cls:
        mock_pipeline = MagicMock()
        mock_pipeline.ingest_file_with_details.return_value = (cleaned_doc, [chunk])
        mock_pipeline_cls.return_value = mock_pipeline

        upload_res = client.post(
            "/api/upload-resume",
            files={"file": ("resume.pdf", b"%PDF-1.4 dummy", "application/pdf")},
        )
        assert upload_res.status_code == 200
        upload_body = upload_res.json()
        assert upload_body["sha256"] == "abc123sha256"
        assert upload_body["total_chunks"] == 1
        assert upload_body["content_text"] == cleaned_doc.content

    # Fetch stored document (used on page reload)
    doc_res = client.get("/api/documents/abc123sha256")
    assert doc_res.status_code == 200
    assert doc_res.json()["total_chunks"] == 1
    assert "Jane Doe" in doc_res.json()["content_text"]

    # Missing document returns 404
    missing_res = client.get("/api/documents/nonexistent_sha")
    assert missing_res.status_code == 404

    # Vector preview works with top_k and returns distance + score
    vec_res = client.post(
        "/api/vector-preview",
        json={"query": "Python FastAPI", "top_k": 3, "sha256": "abc123sha256"},
    )
    assert vec_res.status_code == 200
    vec_body = vec_res.json()
    assert vec_body["count"] == 1
    assert vec_body["matches"][0]["id"] == "abc123sha256_chunk_0"
    assert isinstance(vec_body["matches"][0]["score"], float)


def test_run_agent_endpoint(client, temp_vector_env):
    fake_resume = ResumeSchema(
        personal_info=PersonalInfo(name="Jane Doe", email="jane@example.com"),
        skills=["Python", "LangGraph"],
    )
    fake_match = JobMatchResult(
        job_id="job_1",
        score=0.91,
        job_title="AI Engineer",
        company="Acme AI",
        snippet="Looking for LangGraph and Python skills.",
        explanation="Strong overlap in Python and LangGraph.",
    )

    with patch("src.api.server.run_agentic_pipeline") as mock_run:
        mock_run.return_value = {
            "is_resume": True,
            "extracted_data": fake_resume,
            "validation_errors": [],
            "revision_count": 1,
            "matched_jobs": [fake_match],
        }
        res = client.post(
            "/api/run-agent",
            json={"document_content": "Jane Doe Python LangGraph", "document_id": "abc123"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["is_resume"] is True
        assert body["extracted_data"]["personal_info"]["name"] == "Jane Doe"
        assert body["matched_jobs"][0]["job_title"] == "AI Engineer"
        assert body["matched_jobs"][0]["explanation"] == "Strong overlap in Python and LangGraph."


def test_run_agent_endpoint_handles_agent_exception(client):
    with patch("src.api.server.run_agentic_pipeline", side_effect=AgentException("GEMINI_API_KEY missing")):
        res = client.post(
            "/api/run-agent",
            json={"document_content": "Jane Doe", "document_id": "abc123"},
        )
        assert res.status_code == 502
        assert "GEMINI_API_KEY missing" in res.json()["detail"]


def test_stage2_analyze_track_update_chat_and_delete(client, temp_vector_env):
    from src.models.schemas.schemas import CompanyResearchBrief, ResearchSource, RoleFitAnalysis
    from src.storage.application_store import SQLiteApplicationStore

    app_store = SQLiteApplicationStore(db_path=str(Path(temp_vector_env) / "cpis.db"))
    app_store.save_resume(
        sha256="resume_sha_1",
        filename="jane.pdf",
        content_text="Jane Doe built FastAPI microservices and Python RAG agents.",
    )

    fake_fit = RoleFitAnalysis(
        fit_score=0.89,
        matching_skills=["Python", "FastAPI"],
        missing_skills=["Kubernetes"],
        tailoring_tips=["Highlight FastAPI throughput."],
        summary="Strong match.",
    )
    fake_brief = CompanyResearchBrief(
        company="Stripe",
        role_title="Backend Engineer",
        salary_estimate="$180k - $220k",
        interview_difficulty="Hard",
        interview_rounds=["Phone Screen", "System Design"],
        likely_questions=["Design a rate limiter."],
        prep_plan=["Practice distributed systems."],
        sources=[ResearchSource(title="Levels.fyi", url="https://levels.fyi")],
    )

    with patch("src.api.server.run_role_research_pipeline") as mock_research:
        mock_research.return_value = {
            "fit_analysis": fake_fit,
            "research_brief": fake_brief,
        }
        analyze_res = client.post(
            "/api/applications/analyze",
            json={
                "resume_sha256": "resume_sha_1",
                "company": "Stripe",
                "role_title": "Backend Engineer",
                "job_description": "Python FastAPI Kubernetes payments APIs.",
                "job_url": "https://stripe.com/jobs/1",
                "status": "researching",
            },
        )
        assert analyze_res.status_code == 200
        created = analyze_res.json()["application"]
        app_id = created["id"]
        assert created["status"] == "researching"
        assert created["fit_analysis"]["fit_score"] == 0.89
        assert created["research_brief"]["salary_estimate"] == "$180k - $220k"

    # List applications
    list_res = client.get("/api/applications")
    assert list_res.status_code == 200
    assert list_res.json()["count"] == 1

    # Update status to applied + mock Sheets sync
    with patch("src.api.server.get_tracker_sync") as mock_sync_factory:
        mock_sync = MagicMock()
        mock_sync.sync_application.return_value = {"synced": True, "action": "appended"}
        mock_sync_factory.return_value = mock_sync

        patch_res = client.patch(
            f"/api/applications/{app_id}",
            json={"status": "applied", "notes": "Submitted online"},
        )
        assert patch_res.status_code == 200
        patch_body = patch_res.json()
        assert patch_body["application"]["status"] == "applied"
        assert patch_body["application"]["applied_at"] is not None
        assert patch_body["application"]["sheets_synced"] is True
        assert patch_body["sheets_sync"]["synced"] is True

    # Prep chat
    with patch("src.api.server.answer_prep_question", return_value="Focus on idempotency and retries."):
        chat_res = client.post(
            f"/api/applications/{app_id}/chat",
            json={"question": "What should I focus on?", "history": []},
        )
        assert chat_res.status_code == 200
        assert "idempotency" in chat_res.json()["answer"]

    # Delete application
    del_res = client.delete(f"/api/applications/{app_id}")
    assert del_res.status_code == 200
    assert client.get(f"/api/applications/{app_id}").status_code == 404


def test_unknown_api_route_returns_404_not_spa(client):
    res = client.get("/api/does-not-exist")
    assert res.status_code == 404

