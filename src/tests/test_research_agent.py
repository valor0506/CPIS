"""Unit tests for Stage 2 role fit and web-grounded company research LangGraph."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from src.agents.research_graph import run_role_research_pipeline
from src.agents.research_nodes import answer_prep_question
from src.core.config.config import reset_settings
from src.core.exceptions.exceptions import AgentException
from src.models.schemas.schemas import (
    CompanyResearchBrief,
    JobApplicationRecord,
    PersonalInfo,
    ResumeSchema,
    RoleFitAnalysis,
)


@pytest.fixture
def mock_gemini_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test_gemini_key")
    reset_settings()
    yield
    reset_settings()


@patch("src.agents.research_nodes.ChromaVectorStore")
@patch("src.agents.research_nodes.genai.Client")
def test_role_research_pipeline_success(mock_client_cls, mock_store_cls, mock_gemini_key):
    mock_store = MagicMock()
    mock_store.similarity_search_with_scores.return_value = [
        {"id": "c0", "text": "Built FastAPI microservices and RAG pipelines with Python.", "metadata": {}}
    ]
    mock_store_cls.return_value = mock_store

    fit_response = MagicMock()
    fit_response.text = json.dumps({
        "fit_score": 0.85,
        "matching_skills": ["Python", "FastAPI"],
        "missing_skills": ["Kubernetes"],
        "tailoring_tips": ["Quantify API latency improvements."],
        "summary": "Strong backend and AI engineering match.",
    })

    research_response = MagicMock()
    research_response.text = (
        "```json\n"
        + json.dumps({
            "company": "Stripe",
            "role_title": "Backend Engineer",
            "salary_estimate": "$185k - $230k",
            "interview_difficulty": "Hard — heavy focus on reliability and API design",
            "interview_rounds": ["Recruiter Screen", "Pair Programming", "System Design"],
            "likely_questions": ["Design an idempotent webhook delivery service."],
            "prep_plan": ["Practice live debugging and Kubernetes deployment fundamentals."],
        })
        + "\n```"
    )
    research_response.candidates = [
        SimpleNamespace(
            grounding_metadata=SimpleNamespace(
                grounding_chunks=[
                    SimpleNamespace(web=SimpleNamespace(title="Levels.fyi Stripe", uri="https://levels.fyi/stripe"))
                ]
            )
        )
    ]

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = [fit_response, research_response]
    mock_client_cls.return_value = mock_client

    resume = ResumeSchema(
        personal_info=PersonalInfo(name="Alex", email="alex@example.com"),
        skills=["Python", "FastAPI"],
    )

    state = run_role_research_pipeline(
        resume_sha256="sha_abc",
        resume_text="Built FastAPI services.",
        company="Stripe",
        role_title="Backend Engineer",
        job_description="Looking for Python, FastAPI, Kubernetes.",
        extracted_resume=resume,
    )

    assert state["fit_analysis"] is not None
    assert state["fit_analysis"].fit_score == 0.85
    assert "Kubernetes" in state["fit_analysis"].missing_skills

    assert state["research_brief"] is not None
    assert state["research_brief"].salary_estimate == "$185k - $230k"
    assert len(state["research_brief"].sources) == 1
    assert state["research_brief"].sources[0].url == "https://levels.fyi/stripe"


def test_role_research_requires_api_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    reset_settings()

    with pytest.raises(AgentException, match="GEMINI_API_KEY is not set"):
        run_role_research_pipeline(
            resume_sha256="sha_abc",
            resume_text="Python developer",
            company="Acme",
            role_title="SDE",
            job_description="Python",
        )


@patch("src.agents.research_nodes.ChromaVectorStore")
@patch("src.agents.research_nodes.genai.Client")
def test_answer_prep_question_grounded(mock_client_cls, mock_store_cls, mock_gemini_key):
    mock_store = MagicMock()
    mock_store.similarity_search_with_scores.return_value = [
        {"id": "c0", "text": "Implemented idempotent retry logic in FastAPI.", "metadata": {}}
    ]
    mock_store_cls.return_value = mock_store

    chat_response = MagicMock()
    chat_response.text = "Highlight your FastAPI idempotent retry work when answering Stripe API questions."
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = chat_response
    mock_client_cls.return_value = mock_client

    record = JobApplicationRecord(
        id="app1",
        resume_sha256="sha_abc",
        company="Stripe",
        role_title="Backend Engineer",
        status="researching",
        fit_analysis=RoleFitAnalysis(
            fit_score=0.85,
            matching_skills=["FastAPI"],
            missing_skills=["Kubernetes"],
            tailoring_tips=[],
            summary="Good fit.",
        ),
        research_brief=CompanyResearchBrief(
            company="Stripe",
            role_title="Backend Engineer",
            salary_estimate="$190k",
            interview_difficulty="Hard",
        ),
        created_at="2026-12-12T00:00:00Z",
        updated_at="2026-12-12T00:00:00Z",
    )

    reply = answer_prep_question(
        application=record,
        resume_text="Implemented retry logic.",
        question="How should I pitch my backend experience?",
    )
    assert "FastAPI" in reply


@patch("src.agents.research_nodes.ChromaVectorStore")
@patch("src.agents.research_nodes.genai.Client")
def test_role_research_structured_fallback_when_search_returns_prose(
    mock_client_cls, mock_store_cls, mock_gemini_key
):
    """Verify 2-step structured extraction fallback when grounded search returns non-JSON prose."""
    mock_store = MagicMock()
    mock_store.similarity_search_with_scores.return_value = []
    mock_store_cls.return_value = mock_store

    fit_response = MagicMock()
    fit_response.text = json.dumps({
        "fit_score": 0.78,
        "matching_skills": ["Python"],
        "missing_skills": ["Go"],
        "tailoring_tips": ["Emphasize distributed systems."],
        "summary": "Solid backend fit.",
    })

    prose_search_response = MagicMock()
    prose_search_response.text = (
        "Based on recent reports, Stripe Backend Engineers earn $180k-$225k and face a Hard system design loop."
    )
    prose_search_response.candidates = [
        SimpleNamespace(
            grounding_metadata=SimpleNamespace(
                grounding_chunks=[
                    SimpleNamespace(web=SimpleNamespace(title="Glassdoor", uri="https://glassdoor.com/stripe"))
                ]
            )
        )
    ]

    structured_fallback_response = MagicMock()
    structured_fallback_response.text = json.dumps({
        "company": "Stripe",
        "role_title": "Backend Engineer",
        "salary_estimate": "$180k - $225k",
        "interview_difficulty": "Hard",
        "interview_rounds": ["System Design", "Integration"],
        "likely_questions": ["Design a payment ledger."],
        "prep_plan": ["Review Stripe API reliability patterns."],
        "sources": [],
    })

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = [
        fit_response,
        prose_search_response,
        structured_fallback_response,
    ]
    mock_client_cls.return_value = mock_client

    state = run_role_research_pipeline(
        resume_sha256="sha_abc",
        resume_text="Python backend engineer.",
        company="Stripe",
        role_title="Backend Engineer",
        job_description="Go and Python backend APIs.",
    )

    assert state["research_brief"] is not None
    assert state["research_brief"].salary_estimate == "$180k - $225k"
    assert state["research_brief"].sources[0].url == "https://glassdoor.com/stripe"
