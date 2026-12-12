"""LangGraph nodes and grounded Q&A for Stage 2 role fit and company research."""

import json
import re
from typing import Any, Dict, List, Optional, TypedDict

from google import genai
from google.genai import types

from src.core.config.config import get_settings
from src.core.exceptions.exceptions import AgentException
from src.core.logger.logger import setup_logger
from src.models.schemas.schemas import (
    CompanyResearchBrief,
    JobApplicationRecord,
    ResearchSource,
    ResumeSchema,
    RoleFitAnalysis,
)
from src.storage.vector_store import ChromaVectorStore

logger = setup_logger("research_nodes")


class ResearchAgentState(TypedDict):
    """Immutable state flowing through the Stage 2 research LangGraph."""

    resume_sha256: str
    resume_text: str
    extracted_resume: Optional[ResumeSchema]
    company: str
    role_title: str
    job_description: str
    fit_analysis: Optional[RoleFitAnalysis]
    research_brief: Optional[CompanyResearchBrief]


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    """Parse JSON even if wrapped in markdown code fences or prose."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        first_brace = cleaned.find("{")
        last_brace = cleaned.rfind("}")
        if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
            cleaned = cleaned[first_brace : last_brace + 1]
    return json.loads(cleaned)


def _extract_grounding_sources(response: Any) -> List[ResearchSource]:
    """Extract unique web citation links from Gemini grounding metadata."""
    sources: List[ResearchSource] = []
    seen_urls = set()

    candidates = getattr(response, "candidates", None) or []
    for candidate in candidates:
        metadata = getattr(candidate, "grounding_metadata", None)
        if not metadata:
            continue
        chunks = getattr(metadata, "grounding_chunks", None) or []
        for chunk in chunks:
            web = getattr(chunk, "web", None)
            if not web:
                continue
            url = getattr(web, "uri", None)
            title = getattr(web, "title", None) or url
            if url and url not in seen_urls:
                seen_urls.add(url)
                sources.append(ResearchSource(title=str(title), url=str(url)))

    return sources[:8]


def _retrieve_resume_context(
    resume_sha256: str,
    query: str,
    fallback_text: str,
    k: int = 4,
) -> str:
    """Fetch top-k relevant resume chunks from ChromaDB scoped to resume_sha256."""
    try:
        store = ChromaVectorStore(collection_name="cpis_documents")
        matches = store.similarity_search_with_scores(
            query=query,
            k=k,
            where={"sha256": resume_sha256},
        )
        if matches:
            return "\n\n---\n\n".join(m["text"] for m in matches)
    except Exception as e:
        logger.warning(f"Chroma resume lookup failed, falling back to full text: {e}")

    return fallback_text[:3000]


def analyze_fit(state: ResearchAgentState) -> Dict[str, Any]:
    """Compare candidate resume context against the target role description."""
    settings = get_settings()
    if not settings.GEMINI_API_KEY:
        raise AgentException("GEMINI_API_KEY is not set. Cannot run role fit analysis.")

    company = state["company"]
    role_title = state["role_title"]
    job_description = state["job_description"]
    resume_context = _retrieve_resume_context(
        resume_sha256=state["resume_sha256"],
        query=f"{role_title} {job_description[:600]}",
        fallback_text=state["resume_text"],
        k=4,
    )

    structured_summary = ""
    if state.get("extracted_resume"):
        structured_summary = (
            f"\nStructured Candidate Profile:\n"
            f"{state['extracted_resume'].model_dump_json()}\n"
        )

    prompt = (
        f"You are an expert technical career advisor. Evaluate how well this candidate fits "
        f"the target role at {company}.\n\n"
        f"Target Role: {role_title}\n"
        f"Target Company: {company}\n"
        f"Job Description:\n{job_description[:4000]}\n\n"
        f"Relevant Candidate Resume Excerpts:\n{resume_context}\n"
        f"{structured_summary}\n"
        f"Return a fit_score between 0.0 and 1.0, concrete matching_skills, key missing_skills, "
        f"actionable tailoring_tips for their resume, and a concise 2-3 sentence summary."
    )

    try:
        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=RoleFitAnalysis,
            ),
        )
        fit = RoleFitAnalysis.model_validate_json(response.text)
        return {"fit_analysis": fit}
    except Exception as e:
        logger.error(f"Role fit analysis failed: {e}")
        raise AgentException(f"Role fit analysis failed: {str(e)}", original_exception=e)


def research_company(state: ResearchAgentState) -> Dict[str, Any]:
    """Use Google Search grounding to research salary, difficulty, questions, and prep plan."""
    settings = get_settings()
    if not settings.GEMINI_API_KEY:
        raise AgentException("GEMINI_API_KEY is not set. Cannot run web-grounded company research.")

    company = state["company"]
    role_title = state["role_title"]
    fit = state.get("fit_analysis")
    gaps = fit.missing_skills if fit else []

    prompt = (
        f"Research the role '{role_title}' at '{company}' using live Google Search.\n"
        f"Find realistic compensation/salary range, interview difficulty, typical interview rounds, "
        f"likely interview questions for this company and role, and build a focused preparation plan "
        f"addressing these candidate skill gaps: {gaps}.\n\n"
        f"Output ONLY a valid JSON object (no surrounding commentary) with exact keys:\n"
        f'{{\n'
        f'  "company": "{company}",\n'
        f'  "role_title": "{role_title}",\n'
        f'  "salary_estimate": "string (range + currency/region if known)",\n'
        f'  "interview_difficulty": "string (e.g. Medium / Hard with brief reason)",\n'
        f'  "interview_rounds": ["round 1", "round 2"],\n'
        f'  "likely_questions": ["question 1", "question 2", "..."],\n'
        f'  "prep_plan": ["step 1", "step 2", "..."]\n'
        f'}}'
    )

    try:
        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                tools=[types.Tool(google_search=types.GoogleSearch())],
            ),
        )
        sources = _extract_grounding_sources(response)

        try:
            parsed = _extract_json_object(response.text or "")
            brief = CompanyResearchBrief(
                company=str(parsed.get("company") or company),
                role_title=str(parsed.get("role_title") or role_title),
                salary_estimate=str(parsed.get("salary_estimate") or "Not publicly disclosed"),
                interview_difficulty=str(parsed.get("interview_difficulty") or "Medium"),
                interview_rounds=[str(x) for x in (parsed.get("interview_rounds") or [])],
                likely_questions=[str(x) for x in (parsed.get("likely_questions") or [])],
                prep_plan=[str(x) for x in (parsed.get("prep_plan") or [])],
                sources=sources,
            )
        except Exception as parse_err:
            logger.warning(
                f"Grounded search response was not valid JSON ({parse_err}); running structured extraction fallback."
            )
            structure_prompt = (
                f"Convert the following company research notes for '{role_title}' at '{company}' "
                f"into the requested JSON schema.\n\nResearch Notes:\n{response.text}"
            )
            structured_resp = client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=structure_prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=CompanyResearchBrief,
                ),
            )
            structured_brief = CompanyResearchBrief.model_validate_json(structured_resp.text)
            brief = structured_brief.model_copy(update={"sources": sources})

        return {"research_brief": brief}
    except Exception as e:
        logger.error(f"Web-grounded company research failed: {e}")
        raise AgentException(f"Company research failed: {str(e)}", original_exception=e)


def answer_prep_question(
    application: JobApplicationRecord,
    resume_text: str,
    question: str,
    history: Optional[List[Dict[str, str]]] = None,
) -> str:
    """Answer follow-up interview prep questions grounded in resume chunks and the research brief."""
    settings = get_settings()
    if not settings.GEMINI_API_KEY:
        raise AgentException("GEMINI_API_KEY is not set. Cannot run prep chat.")

    resume_context = _retrieve_resume_context(
        resume_sha256=application.resume_sha256,
        query=question,
        fallback_text=resume_text,
        k=4,
    )

    fit_json = application.fit_analysis.model_dump_json() if application.fit_analysis else "{}"
    brief_json = application.research_brief.model_dump_json() if application.research_brief else "{}"

    history_lines = []
    for turn in (history or [])[-6:]:
        role = turn.get("role", "user")
        content = turn.get("content", "")
        history_lines.append(f"{role.upper()}: {content}")
    history_block = "\n".join(history_lines)

    prompt = (
        f"You are the candidate's personal interview prep coach for {application.role_title} at {application.company}.\n"
        f"Answer concisely, concretely, and grounded in the candidate's actual resume and the role research brief.\n\n"
        f"Relevant Resume Chunks:\n{resume_context}\n\n"
        f"Fit Analysis:\n{fit_json}\n\n"
        f"Company Research Brief:\n{brief_json}\n\n"
        f"Conversation History:\n{history_block}\n\n"
        f"Candidate Question: {question}"
    )

    try:
        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt,
        )
        return (response.text or "").strip()
    except Exception as e:
        logger.error(f"Prep chat failed: {e}")
        raise AgentException(f"Prep chat failed: {str(e)}", original_exception=e)
