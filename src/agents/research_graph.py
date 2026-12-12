"""LangGraph workflow compilation for Stage 2 role fit and company research."""

from typing import Optional

from langgraph.graph import END, START, StateGraph

from src.agents.research_nodes import (
    ResearchAgentState,
    analyze_fit,
    research_company,
)
from src.core.logger.logger import setup_logger
from src.models.schemas.schemas import ResumeSchema

logger = setup_logger("research_graph")

builder = StateGraph(ResearchAgentState)
builder.add_node("analyze_fit", analyze_fit)
builder.add_node("research_company", research_company)

builder.add_edge(START, "analyze_fit")
builder.add_edge("analyze_fit", "research_company")
builder.add_edge("research_company", END)

research_graph = builder.compile()


def run_role_research_pipeline(
    resume_sha256: str,
    resume_text: str,
    company: str,
    role_title: str,
    job_description: str,
    extracted_resume: Optional[ResumeSchema] = None,
) -> ResearchAgentState:
    """Execute the Stage 2 fit-analysis and web-grounded company research graph."""
    initial_state: ResearchAgentState = {
        "resume_sha256": resume_sha256,
        "resume_text": resume_text,
        "extracted_resume": extracted_resume,
        "company": company,
        "role_title": role_title,
        "job_description": job_description,
        "fit_analysis": None,
        "research_brief": None,
    }

    logger.info(f"Running Stage 2 research pipeline for {company} — {role_title}")
    return research_graph.invoke(initial_state)
