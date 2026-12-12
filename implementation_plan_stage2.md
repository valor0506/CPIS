# Implementation Plan — CPIS Stage 2: Role Fit, Web-Grounded Interview Research & Application Tracker

## Problem Statement
Job seekers researching multiple roles face three disconnected bottlenecks:
1. Manually comparing a resume against a target job description to spot gaps.
2. Searching across multiple sites for company-specific salary ranges, interview rounds, difficulty, and likely questions.
3. Tracking which roles are only being researched vs. actually applied to, and manually maintaining a spreadsheet.

Stage 2 turns CPIS into a personal job-application copilot grounded in the candidate's resume (Phase 1–3) and live web research.

## Architecture Overview
- **Persistence (`src/storage/application_store.py`)**: `BaseApplicationStore` interface + `SQLiteApplicationStore` (`data/cpis.db`) storing ingested resumes (including cached `ResumeSchema`) and tracked applications (`status`: `researching`, `applied`, `interviewing`, `offer`, `rejected`).
- **Spreadsheet Sync (`src/integrations/sheets_sync.py`)**: `BaseTrackerSync` interface + `GoogleSheetsTrackerSync` (using `google-api-python-client` when `GOOGLE_SHEETS_SPREADSHEET_ID` and `GOOGLE_APPLICATION_CREDENTIALS` are configured) + `NoOpTrackerSync` fallback so local tracking works without Google Cloud setup.
- **Agentic Research (`src/agents/research_nodes.py`, `src/agents/research_graph.py`)**:
  - `analyze_fit`: Evaluates candidate `ResumeSchema` + ChromaDB resume chunks against the target `company`, `role_title`, and `job_description` to produce `RoleFitAnalysis`.
  - `research_company`: Uses `gemini-2.5-flash` with Google Search grounding (`types.GoogleSearch()`) to gather real-time salary estimates, interview difficulty, rounds, likely questions, and a prioritized prep plan (`CompanyResearchBrief` + source URLs).
  - `answer_prep_question`: Grounded follow-up Q&A using ChromaDB resume chunks + stored fit/research brief.
- **API Bridge (`src/api/server.py`)**:
  - `POST /api/applications/analyze`
  - `GET /api/applications`
  - `PATCH /api/applications/{app_id}`
  - `DELETE /api/applications/{app_id}`
  - `POST /api/applications/{app_id}/chat`
- **Frontend (`frontend/`)**:
  - `ResultsPage.tsx`: Adds **04 — Role Research & Prep** tab with target job form, fit/gap breakdown, salary/difficulty/interview brief, `Save as Researching` / `Mark as Applied` actions, and Prep Coach Q&A chat.
  - `ApplicationsPage.tsx`: Tabular application tracker at `/applications` with status updates, notes, and Google Sheets sync status.
