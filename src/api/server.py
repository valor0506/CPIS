"""FastAPI Backend Bridge for CPIS Phases 1-3 and Stage 2 Copilot.

Provides REST endpoints to upload resumes (Phase 1), query vector embeddings
& chunks (Phase 2), execute the LangGraph agent pipeline (Phase 3), and run
web-grounded role research, prep chat, and application tracking (Stage 2).
"""

import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.agents.graph import run_agentic_pipeline
from src.agents.research_graph import run_role_research_pipeline
from src.agents.research_nodes import answer_prep_question
from src.core.config.config import get_settings
from src.core.exceptions.exceptions import (
    AgentException,
    IngestionException,
    ValidationException,
)
from src.core.logger.logger import setup_logger
from src.ingestion.pipeline import IngestionPipeline
from src.integrations.sheets_sync import get_tracker_sync
from src.models.schemas.schemas import ApplicationStatus, ResumeSchema
from src.storage.application_store import SQLiteApplicationStore
from src.storage.vector_store import ChromaVectorStore

logger = setup_logger("api_server")

DEFAULT_COLLECTION_NAME = "cpis_documents"

app = FastAPI(
    title="CPIS Career Path Intelligence API",
    description="Interactive backend bridge for CPIS ingestion, RAG, research, and application tracking",
    version="2.0.0",
)

_settings = get_settings()
_origins = [origin.strip() for origin in _settings.ALLOWED_ORIGINS.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins or ["http://localhost:5173"],
    allow_credentials="*" not in _origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


class VectorQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, description="Query text to search across indexed chunks")
    top_k: int = Field(default=5, ge=1, le=20, description="Number of top chunks to retrieve")
    sha256: Optional[str] = Field(default=None, description="Optional document SHA-256 filter")


class AgentRunRequest(BaseModel):
    document_content: str = Field(..., min_length=1, description="Raw parsed text content of the resume")
    document_id: str = Field(..., min_length=1, description="SHA-256 fingerprint reference")


class AnalyzeApplicationRequest(BaseModel):
    resume_sha256: str = Field(..., min_length=1, description="SHA-256 of the candidate's resume")
    company: str = Field(..., min_length=1, description="Target company name")
    role_title: str = Field(..., min_length=1, description="Target role title")
    job_description: str = Field(..., min_length=1, description="Job description or requirements text")
    job_url: Optional[str] = Field(default=None, description="Optional job posting URL")
    status: ApplicationStatus = Field(default="researching", description="Initial tracking status")
    resume_text: Optional[str] = Field(default=None, description="Optional fallback resume text")
    notes: str = Field(default="", description="Optional candidate notes")


class UpdateApplicationRequest(BaseModel):
    status: Optional[ApplicationStatus] = Field(default=None, description="Updated pipeline status")
    notes: Optional[str] = Field(default=None, description="Updated personal notes")
    sync_to_sheets: Optional[bool] = Field(
        default=None,
        description="Whether to sync the updated record to Google Sheets",
    )


class ChatTurn(BaseModel):
    role: str = Field(..., description="'user' or 'assistant'")
    content: str = Field(..., description="Message content")


class PrepChatRequest(BaseModel):
    question: str = Field(..., min_length=1, description="Candidate's interview prep question")
    history: List[ChatTurn] = Field(default_factory=list, description="Recent chat turns")


def _get_app_store() -> SQLiteApplicationStore:
    return SQLiteApplicationStore()


@app.get("/api/health")
def health_check() -> Dict[str, Any]:
    """Health check endpoint providing status and system readiness."""
    settings = get_settings()
    return {
        "status": "healthy",
        "service": "CPIS Agentic Intelligence Engine",
        "sheets_configured": bool(
            settings.GOOGLE_SHEETS_SPREADSHEET_ID and settings.GOOGLE_APPLICATION_CREDENTIALS
        ),
        "phases_active": [
            "Phase 1: Deterministic Document Ingestion",
            "Phase 2: Semantic Chunking & Vector Store (ChromaDB)",
            "Phase 3: LangGraph Agentic Pipeline with Self-Correction",
            "Stage 2: Web-Grounded Role Research & Application Tracker",
        ],
    }


@app.post("/api/upload-resume")
async def upload_resume(file: UploadFile = File(...)) -> Dict[str, Any]:
    """Ingest a PDF resume through Phase 1 and Phase 2 pipelines and persist metadata."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing uploaded filename.")

    safe_filename = Path(file.filename).name
    if not safe_filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    temp_dir = tempfile.mkdtemp()
    temp_path = Path(temp_dir) / safe_filename

    try:
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        pipeline = IngestionPipeline()
        cleaned_doc, chunks = pipeline.ingest_file_with_details(temp_path)
        sha256 = cleaned_doc.metadata.sha256

        _get_app_store().save_resume(
            sha256=sha256,
            filename=safe_filename,
            content_text=cleaned_doc.content,
            file_size_bytes=cleaned_doc.metadata.file_size_bytes,
            page_count=cleaned_doc.metadata.page_count,
            total_chunks=len(chunks),
        )

        return {
            "status": "success",
            "filename": safe_filename,
            "sha256": sha256,
            "collection": DEFAULT_COLLECTION_NAME,
            "file_size_bytes": cleaned_doc.metadata.file_size_bytes,
            "page_count": cleaned_doc.metadata.page_count,
            "content_length": len(cleaned_doc.content),
            "content_text": cleaned_doc.content,
            "content_preview": cleaned_doc.content[:1200],
            "total_chunks": len(chunks),
            "chunks": [
                {
                    "id": chunk.id,
                    "text": chunk.text,
                    "metadata": chunk.metadata,
                }
                for chunk in chunks[:6]
            ],
        }

    except ValidationException as e:
        logger.warning(f"Validation failed for uploaded resume '{safe_filename}': {e}")
        raise HTTPException(status_code=400, detail=e.message)
    except IngestionException as e:
        logger.warning(f"Ingestion failed for uploaded resume '{safe_filename}': {e}")
        if isinstance(e.original_exception, ValidationException):
            raise HTTPException(status_code=400, detail=e.original_exception.message)
        raise HTTPException(status_code=422, detail=e.message)
    except Exception as e:
        logger.error(f"Unexpected error processing uploaded resume: {e}")
        raise HTTPException(status_code=500, detail="Internal error while processing resume.")
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


@app.get("/api/documents/{sha256}")
def get_document(sha256: str) -> Dict[str, Any]:
    """Retrieve stored document metadata, chunks, and cached extraction for a SHA-256."""
    try:
        stored_resume = _get_app_store().get_resume(sha256)
        store = ChromaVectorStore(collection_name=DEFAULT_COLLECTION_NAME)
        chunks = store.get_document_chunks(sha256)

        if not stored_resume and not chunks:
            raise HTTPException(status_code=404, detail="Document not found.")

        if stored_resume:
            content_text = stored_resume["content_text"]
            filename = stored_resume["filename"]
            file_size_bytes = stored_resume["file_size_bytes"]
            page_count = stored_resume["page_count"]
            total_chunks = stored_resume["total_chunks"] or len(chunks)
            extracted_data = stored_resume["extracted_data"]
        else:
            source_path = str(chunks[0].metadata.get("source_path", ""))
            filename = Path(source_path).name if source_path else f"{sha256[:12]}.pdf"
            content_text = "\n\n".join(c.text for c in chunks)
            file_size_bytes = None
            page_count = None
            total_chunks = len(chunks)
            extracted_data = None

        return {
            "status": "success",
            "filename": filename,
            "sha256": sha256,
            "collection": DEFAULT_COLLECTION_NAME,
            "file_size_bytes": file_size_bytes,
            "page_count": page_count,
            "content_length": len(content_text),
            "content_text": content_text,
            "content_preview": content_text[:1200],
            "total_chunks": total_chunks,
            "extracted_data": extracted_data,
            "chunks": [
                {
                    "id": chunk.id,
                    "text": chunk.text,
                    "metadata": chunk.metadata,
                }
                for chunk in chunks[:6]
            ],
        }
    except HTTPException:
        raise
    except IngestionException as e:
        logger.error(f"Failed to retrieve document '{sha256}': {e}")
        raise HTTPException(status_code=500, detail=e.message)


@app.post("/api/vector-preview")
def vector_search(payload: VectorQueryRequest) -> Dict[str, Any]:
    """Search ChromaDB vector store for relevant chunks matching a query."""
    try:
        store = ChromaVectorStore(collection_name=DEFAULT_COLLECTION_NAME)
        where = {"sha256": payload.sha256} if payload.sha256 else None
        results = store.similarity_search_with_scores(
            query=payload.query,
            k=payload.top_k,
            where=where,
        )
        return {
            "status": "success",
            "query": payload.query,
            "count": len(results),
            "matches": results,
        }
    except IngestionException as e:
        logger.error(f"Vector search failed: {e}")
        raise HTTPException(status_code=500, detail=e.message)
    except Exception as e:
        logger.error(f"Unexpected vector search failure: {e}")
        raise HTTPException(status_code=500, detail="Internal error during vector search.")


@app.post("/api/run-agent")
def run_agent(payload: AgentRunRequest) -> Dict[str, Any]:
    """Execute LangGraph agent workflow with resume content."""
    try:
        final_state = run_agentic_pipeline(
            document_content=payload.document_content,
            document_id=payload.document_id,
        )

        extracted_data_obj = final_state.get("extracted_data")
        extracted_data_dump = None
        if extracted_data_obj:
            extracted_data_dump = extracted_data_obj.model_dump()
            _get_app_store().update_resume_extraction(payload.document_id, extracted_data_obj)

        matched_jobs_dump: List[Dict[str, Any]] = []
        for job in final_state.get("matched_jobs", []):
            if hasattr(job, "model_dump"):
                matched_jobs_dump.append(job.model_dump())
            elif isinstance(job, dict):
                matched_jobs_dump.append(job)

        return {
            "status": "success",
            "document_id": payload.document_id,
            "is_resume": final_state.get("is_resume"),
            "extracted_data": extracted_data_dump,
            "validation_errors": final_state.get("validation_errors", []),
            "revision_count": final_state.get("revision_count", 0),
            "matched_jobs": matched_jobs_dump,
        }
    except AgentException as e:
        logger.error(f"Agent execution failed: {e}")
        raise HTTPException(status_code=502, detail=e.message)
    except Exception as e:
        logger.error(f"Unexpected agent execution failure: {e}")
        raise HTTPException(status_code=500, detail="Internal error during agent execution.")


@app.post("/api/applications/analyze")
def analyze_and_track_application(payload: AnalyzeApplicationRequest) -> Dict[str, Any]:
    """Run Stage 2 fit + web-grounded research for a target role and persist to tracker."""
    store = _get_app_store()
    resume_record = store.get_resume(payload.resume_sha256)

    resume_text = payload.resume_text or (resume_record["content_text"] if resume_record else "")
    if not resume_text:
        chunks = ChromaVectorStore(collection_name=DEFAULT_COLLECTION_NAME).get_document_chunks(
            payload.resume_sha256
        )
        resume_text = "\n\n".join(c.text for c in chunks)

    if not resume_text:
        raise HTTPException(
            status_code=404,
            detail="Resume text not found. Upload the resume before running role research.",
        )

    extracted_resume: Optional[ResumeSchema] = None
    if resume_record and resume_record.get("extracted_data"):
        extracted_resume = ResumeSchema.model_validate(resume_record["extracted_data"])

    try:
        state = run_role_research_pipeline(
            resume_sha256=payload.resume_sha256,
            resume_text=resume_text,
            company=payload.company,
            role_title=payload.role_title,
            job_description=payload.job_description,
            extracted_resume=extracted_resume,
        )

        record = store.create_application(
            resume_sha256=payload.resume_sha256,
            company=payload.company,
            role_title=payload.role_title,
            job_url=payload.job_url,
            job_description=payload.job_description,
            status=payload.status,
            fit_analysis=state.get("fit_analysis"),
            research_brief=state.get("research_brief"),
            notes=payload.notes,
        )

        sheets_result: Dict[str, Any] = {"synced": False, "reason": "Only synced when marked applied or requested."}
        if record.status == "applied":
            sheets_result = get_tracker_sync().sync_application(record)
            if sheets_result.get("synced"):
                record = store.update_application(record.id, sheets_synced=True) or record

        return {
            "status": "success",
            "application": record.model_dump(),
            "sheets_sync": sheets_result,
        }
    except AgentException as e:
        logger.error(f"Role research failed: {e}")
        raise HTTPException(status_code=502, detail=e.message)
    except Exception as e:
        logger.error(f"Unexpected error during application analysis: {e}")
        raise HTTPException(status_code=500, detail="Internal error during role research.")


@app.get("/api/applications")
def list_applications(
    status: Optional[ApplicationStatus] = Query(default=None),
    resume_sha256: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    """List all tracked job applications."""
    settings = get_settings()
    records = _get_app_store().list_applications(status=status, resume_sha256=resume_sha256)
    return {
        "status": "success",
        "count": len(records),
        "sheets_configured": bool(
            settings.GOOGLE_SHEETS_SPREADSHEET_ID and settings.GOOGLE_APPLICATION_CREDENTIALS
        ),
        "applications": [r.model_dump() for r in records],
    }


@app.get("/api/applications/{app_id}")
def get_application(app_id: str) -> Dict[str, Any]:
    """Get a single tracked job application."""
    record = _get_app_store().get_application(app_id)
    if not record:
        raise HTTPException(status_code=404, detail="Application not found.")
    return {
        "status": "success",
        "application": record.model_dump(),
    }


@app.patch("/api/applications/{app_id}")
def update_application(app_id: str, payload: UpdateApplicationRequest) -> Dict[str, Any]:
    """Update status/notes for a tracked application and optionally sync to Google Sheets."""
    store = _get_app_store()
    updated = store.update_application(
        app_id=app_id,
        status=payload.status,
        notes=payload.notes,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Application not found.")

    should_sync = (
        payload.sync_to_sheets
        if payload.sync_to_sheets is not None
        else (updated.status == "applied" or updated.sheets_synced)
    )

    sheets_result: Dict[str, Any] = {"synced": False, "reason": "Sync skipped."}
    if should_sync:
        sheets_result = get_tracker_sync().sync_application(updated)
        if sheets_result.get("synced"):
            updated = store.update_application(app_id, sheets_synced=True) or updated

    return {
        "status": "success",
        "application": updated.model_dump(),
        "sheets_sync": sheets_result,
    }


@app.delete("/api/applications/{app_id}")
def delete_application(app_id: str) -> Dict[str, Any]:
    """Delete a tracked application."""
    deleted = _get_app_store().delete_application(app_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Application not found.")
    return {"status": "success", "deleted_id": app_id}


@app.post("/api/applications/{app_id}/chat")
def prep_chat(app_id: str, payload: PrepChatRequest) -> Dict[str, Any]:
    """Answer follow-up interview prep questions for a tracked application."""
    store = _get_app_store()
    record = store.get_application(app_id)
    if not record:
        raise HTTPException(status_code=404, detail="Application not found.")

    resume_record = store.get_resume(record.resume_sha256)
    resume_text = resume_record["content_text"] if resume_record else ""

    try:
        answer = answer_prep_question(
            application=record,
            resume_text=resume_text,
            question=payload.question,
            history=[turn.model_dump() for turn in payload.history],
        )
        return {
            "status": "success",
            "application_id": app_id,
            "answer": answer,
        }
    except AgentException as e:
        logger.error(f"Prep chat failed: {e}")
        raise HTTPException(status_code=502, detail=e.message)
    except Exception as e:
        logger.error(f"Unexpected prep chat failure: {e}")
        raise HTTPException(status_code=500, detail="Internal error during prep chat.")


# Serve built React SPA when frontend/dist exists (single-container deployment)
_FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _FRONTEND_DIST.is_dir():
    _assets_dir = _FRONTEND_DIST / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="frontend_assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail="API endpoint not found.")
        candidate = (_FRONTEND_DIST / full_path).resolve()
        if (
            full_path
            and candidate.is_file()
            and candidate.is_relative_to(_FRONTEND_DIST.resolve())
        ):
            return FileResponse(candidate)
        return FileResponse(_FRONTEND_DIST / "index.html")
