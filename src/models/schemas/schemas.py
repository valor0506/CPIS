"""Document schemas for CPIS.

Defines the structure of ingested documents and their metadata to ensure
type safety and consistency across the pipeline.
"""

from typing import Dict, Any, Optional, List, Literal
from pydantic import BaseModel, Field, ConfigDict


class DocumentMetadata(BaseModel):
    """Metadata for an ingested document."""

    source_path: str = Field(..., description="The original file path or URL of the document.")
    file_size_bytes: int = Field(..., description="Size of the file in bytes.")
    page_count: int = Field(default=0, description="Total number of pages parsed.")
    sha256: str = Field(..., description="SHA-256 checksum of the file to prevent duplicate processing.")
    custom_metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional custom metadata fields.")

    model_config = ConfigDict(frozen=True)


class Document(BaseModel):
    """Represents a validated, parsed document inside CPIS."""

    content: str = Field(..., description="The main text contents of the document.")
    metadata: DocumentMetadata = Field(..., description="Associated document metadata.")

    model_config = ConfigDict(frozen=True)


class DocumentChunk(BaseModel):
    """Represents a single chunk of an ingested document."""

    id: str = Field(..., description="Unique identifier for the chunk, e.g., {sha256}_chunk_{index}.")
    text: str = Field(..., description="Text content of the chunk.")
    metadata: Dict[str, Any] = Field(..., description="Metadata for the chunk, including page offsets and parent details.")

    model_config = ConfigDict(frozen=True)


class PersonalInfo(BaseModel):
    """Personal contact details extracted from the resume."""

    name: Optional[str] = Field(None, description="Candidate's full name.")
    email: Optional[str] = Field(None, description="Candidate's email address.")
    phone: Optional[str] = Field(None, description="Candidate's phone number.")
    location: Optional[str] = Field(None, description="Candidate's physical location/address.")

    model_config = ConfigDict(frozen=True)


class Education(BaseModel):
    """Education history details."""

    degree: Optional[str] = Field(None, description="Degree or certificate name (e.g., B.S., M.S., Ph.D.).")
    major: Optional[str] = Field(None, description="Field of study or major.")
    institution: Optional[str] = Field(None, description="Name of the university, college, or school.")
    graduation_year: Optional[int] = Field(None, description="Year of graduation or expected graduation.")

    model_config = ConfigDict(frozen=True)


class Experience(BaseModel):
    """Work experience history details."""

    job_title: Optional[str] = Field(None, description="Designation or job title.")
    company: Optional[str] = Field(None, description="Name of the company or employer.")
    duration: Optional[str] = Field(None, description="Employment duration (e.g., '2 years', '2020-2022').")
    description: Optional[str] = Field(None, description="Summary of responsibilities and achievements.")

    model_config = ConfigDict(frozen=True)


class ResumeSchema(BaseModel):
    """Structured candidate data extracted from a resume document."""

    personal_info: PersonalInfo = Field(default_factory=PersonalInfo)
    education: List[Education] = Field(default_factory=list)
    experience: List[Experience] = Field(default_factory=list)
    skills: List[str] = Field(default_factory=list)

    model_config = ConfigDict(frozen=True)


class JobMatchResult(BaseModel):
    """Represents a job match result from a vector database query."""

    job_id: str = Field(..., description="Unique identifier for the matched job/chunk.")
    score: float = Field(..., description="Semantic alignment/similarity score.")
    job_title: Optional[str] = Field(None, description="Title of the matched job position.")
    company: Optional[str] = Field(None, description="Company offering the job position.")
    snippet: str = Field(..., description="Snippet of the matching job text.")
    explanation: Optional[str] = Field(None, description="Explanation of the candidate-role alignment.")

    model_config = ConfigDict(frozen=True)


ApplicationStatus = Literal["researching", "applied", "interviewing", "offer", "rejected"]


class RoleFitAnalysis(BaseModel):
    """Structured resume-to-role fit and gap analysis."""

    fit_score: float = Field(..., ge=0.0, le=1.0, description="Normalized fit score between 0.0 and 1.0.")
    matching_skills: List[str] = Field(default_factory=list, description="Candidate skills matching the role.")
    missing_skills: List[str] = Field(default_factory=list, description="Key requirements missing or weak.")
    tailoring_tips: List[str] = Field(default_factory=list, description="Actionable resume edits for this role.")
    summary: str = Field(..., description="Concise overall fit assessment.")

    model_config = ConfigDict(frozen=True)


class ResearchSource(BaseModel):
    """Web grounding source citation."""

    title: str = Field(..., description="Source page title or domain.")
    url: str = Field(..., description="Source URL.")

    model_config = ConfigDict(frozen=True)


class CompanyResearchBrief(BaseModel):
    """Web-grounded company, compensation, and interview preparation brief."""

    company: str = Field(..., description="Target company name.")
    role_title: str = Field(..., description="Target role title.")
    salary_estimate: str = Field(..., description="Estimated salary/compensation range.")
    interview_difficulty: str = Field(..., description="Expected interview difficulty (e.g., Medium-Hard).")
    interview_rounds: List[str] = Field(default_factory=list, description="Typical interview stages/rounds.")
    likely_questions: List[str] = Field(default_factory=list, description="Common role/company interview questions.")
    prep_plan: List[str] = Field(default_factory=list, description="Prioritized preparation steps.")
    sources: List[ResearchSource] = Field(default_factory=list, description="Web sources used for grounding.")

    model_config = ConfigDict(frozen=True)


class JobApplicationRecord(BaseModel):
    """Persisted job application and research record."""

    id: str = Field(..., description="Unique application ID.")
    resume_sha256: str = Field(..., description="SHA-256 of the associated resume.")
    company: str = Field(..., description="Target company name.")
    role_title: str = Field(..., description="Target role title.")
    job_url: Optional[str] = Field(None, description="Job posting URL.")
    job_description: str = Field(default="", description="Job description text.")
    status: ApplicationStatus = Field(default="researching", description="Current pipeline status.")
    fit_analysis: Optional[RoleFitAnalysis] = Field(None, description="Resume-to-role fit analysis.")
    research_brief: Optional[CompanyResearchBrief] = Field(None, description="Company & interview research brief.")
    notes: str = Field(default="", description="Personal candidate notes.")
    sheets_synced: bool = Field(default=False, description="Whether synced to Google Sheets.")
    applied_at: Optional[str] = Field(None, description="ISO timestamp when marked applied.")
    created_at: str = Field(..., description="ISO creation timestamp.")
    updated_at: str = Field(..., description="ISO last update timestamp.")

    model_config = ConfigDict(frozen=True)

