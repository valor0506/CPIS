"""FastAPI Backend Bridge for CPIS Phases 1-3.

Provides REST endpoints to upload resumes (Phase 1),
query vector embeddings & chunks (Phase 2),
and execute the LangGraph self-correcting agent pipeline (Phase 3).
"""

import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from src.agents.graph import run_agentic_pipeline
from src.core.config.config import get_settings
from src.core.exceptions.exceptions import (
    AgentException,
    IngestionException,
    ValidationException,
)
from src.core.logger.logger import setup_logger
from src.ingestion.pipeline import IngestionPipeline
from src.storage.vector_store import ChromaVectorStore

logger = setup_logger("api_server")

DEFAULT_COLLECTION_NAME = "cpis_documents"

app = FastAPI(
    title="CPIS Career Path Intelligence API",
    description="Interactive backend bridge for CPIS Phases 1, 2, and 3",
    version="1.0.0",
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


@app.get("/api/health")
def health_check() -> Dict[str, Any]:
    """Health check endpoint providing status and system readiness."""
    return {
        "status": "healthy",
        "service": "CPIS Agentic Intelligence Engine",
        "phases_active": [
            "Phase 1: Deterministic Document Ingestion",
            "Phase 2: Semantic Chunking & Vector Store (ChromaDB)",
            "Phase 3: LangGraph Agentic Pipeline with Self-Correction",
        ],
    }


@app.post("/api/upload-resume")
async def upload_resume(file: UploadFile = File(...)) -> Dict[str, Any]:
    """Ingest a PDF resume through Phase 1 and Phase 2 pipelines."""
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
    """Retrieve stored document chunks and reconstructed text for an ingested SHA-256."""
    try:
        store = ChromaVectorStore(collection_name=DEFAULT_COLLECTION_NAME)
        chunks = store.get_document_chunks(sha256)
        if not chunks:
            raise HTTPException(status_code=404, detail="Document not found.")

        source_path = str(chunks[0].metadata.get("source_path", ""))
        filename = Path(source_path).name if source_path else f"{sha256[:12]}.pdf"
        reconstructed_text = "\n\n".join(c.text for c in chunks)

        return {
            "status": "success",
            "filename": filename,
            "sha256": sha256,
            "collection": DEFAULT_COLLECTION_NAME,
            "file_size_bytes": None,
            "page_count": None,
            "content_length": len(reconstructed_text),
            "content_text": reconstructed_text,
            "content_preview": reconstructed_text[:1200],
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
    except HTTPException:
        raise
    except IngestionException as e:
        logger.error(f"Failed to retrieve document '{sha256}': {e}")
        raise HTTPException(status_code=500, detail=str(e))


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
        raise HTTPException(status_code=500, detail=str(e))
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

        extracted_data_dump = None
        if final_state.get("extracted_data"):
            extracted_data_dump = final_state["extracted_data"].model_dump()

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
        raise HTTPException(status_code=502, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected agent execution failure: {e}")
        raise HTTPException(status_code=500, detail="Internal error during agent execution.")
