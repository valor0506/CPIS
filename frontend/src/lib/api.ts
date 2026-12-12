export const API_BASE_URL =
  import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export interface DocumentChunkItem {
  id: string;
  text: string;
  metadata: Record<string, unknown>;
}

export interface UploadResumeResponse {
  status: string;
  filename: string;
  sha256: string;
  collection: string;
  file_size_bytes: number | null;
  page_count: number | null;
  content_length: number;
  content_text: string;
  content_preview: string;
  total_chunks: number;
  chunks: DocumentChunkItem[];
}

export interface VectorMatchItem {
  id: string;
  text: string;
  metadata: Record<string, unknown>;
  distance: number | null;
  score: number | null;
}

export interface VectorSearchResponse {
  status: string;
  query: string;
  count: number;
  matches: VectorMatchItem[];
}

export interface PersonalInfo {
  name: string | null;
  email: string | null;
  phone: string | null;
  location: string | null;
}

export interface EducationItem {
  degree: string | null;
  major: string | null;
  institution: string | null;
  graduation_year: number | null;
}

export interface ExperienceItem {
  job_title: string | null;
  company: string | null;
  duration: string | null;
  description: string | null;
}

export interface ResumeSchema {
  personal_info: PersonalInfo;
  education: EducationItem[];
  experience: ExperienceItem[];
  skills: string[];
}

export interface JobMatchResult {
  job_id: string;
  score: number;
  job_title: string | null;
  company: string | null;
  snippet: string;
  explanation?: string | null;
}

export interface AgentRunResponse {
  status: string;
  document_id: string;
  is_resume: boolean | null;
  extracted_data: ResumeSchema | null;
  validation_errors: string[];
  revision_count: number;
  matched_jobs: JobMatchResult[];
}
