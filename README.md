# Career Pipeline Intelligence System (CPIS)

CPIS is a personal, AI-powered job-application copilot built with **FastAPI**, **LangGraph**, **ChromaDB**, **SQLite**, **Google Gemini (with Google Search Grounding)**, and **React + TypeScript**.

Upload your PDF resume once, analyze your fit against any target company & role, get web-grounded salary/interview/difficulty research and follow-up prep coaching, and track every role as **Researching** or **Applied**—with optional automated **Google Sheets** sync.

---

## Architecture Overview

1. **Phase 1 — Deterministic Document Ingestion (`src/ingestion/`)**
   - `%PDF` magic-byte header validation, size limits, and filename sanitization ([file_validator.py](src/ingestion/validators/file_validator.py)).
   - `pypdf` extraction + SHA-256 fingerprinting ([pdf_loader.py](src/ingestion/loaders/pdf_loader.py)).
   - Regex text sanitization ([document_parser.py](src/ingestion/parsers/document_parser.py)).
2. **Phase 2 — RAG Chunking & Vector Store (`src/storage/vector_store.py`)**
   - Overlapping character chunking (500 chars / 100 overlap) ([chunker.py](src/ingestion/parsers/chunker.py)).
   - ChromaDB cosine similarity store with SHA-256 idempotency (`delete_document` before insert).
   - Defaults to local `all-MiniLM-L6-v2` (384-dim) so adding `GEMINI_API_KEY` for LLM calls never causes vector dimension mismatches.
3. **Phase 3 — Self-Correcting Resume Extraction (`src/agents/graph.py`)**
   - LangGraph cyclic workflow: `classify_document` → `extract_resume` → `validate_data` (retries up to `MAX_REVISION_COUNT=3` when required fields fail validation).
4. **Stage 2 — Role Fit, Web-Grounded Interview Research & Application Tracker**
   - **Role Research Graph (`src/agents/research_graph.py`)**: Compares ChromaDB resume chunks + `ResumeSchema` against a target JD, then uses Gemini + **Google Search Grounding** (`types.GoogleSearch()`) to gather compensation estimates, interview difficulty, typical rounds, likely questions, and a prioritized prep plan with cited web sources.
   - **Prep Coach Q&A**: Grounded conversational Q&A scoped to your resume chunks and the company brief.
   - **Application Tracker (`src/storage/application_store.py`, `src/integrations/sheets_sync.py`)**: Persists resumes and tracked roles (`researching`, `applied`, `interviewing`, `offer`, `rejected`) in SQLite (`data/cpis.db`), with idempotent upsert sync to Google Sheets when configured.

---

## Quick Start (Local Development)

### 1. Backend
```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env        # Add your GEMINI_API_KEY
uvicorn src.api.server:app --port 8000 --reload
```

### 2. Frontend
```bash
cd frontend
npm ci
cp .env.example .env
npm run dev
```

### 3. Tests & Checks
```bash
python -m pytest src/tests/ -v
npm --prefix frontend run lint
npm --prefix frontend run build
```

---

## Deployment (Single Docker Container)
CPIS ships with a multi-stage `Dockerfile` and `docker-compose.yml` that builds the React frontend, serves it alongside the FastAPI backend on port `8000`, and mounts `./data` for SQLite + ChromaDB persistence:
```bash
docker compose up --build -d
```
