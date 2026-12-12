export const API_BASE_URL =
  import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? "http://localhost:8000" : "");

export interface DocumentChunkItem {
  id: string;
  text: string;
  metadata: Record<string, unknown>;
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
  extracted_data?: ResumeSchema | null;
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

export type ApplicationStatus =
  | "researching"
  | "applied"
  | "interviewing"
  | "offer"
  | "rejected";

export interface RoleFitAnalysis {
  fit_score: number;
  matching_skills: string[];
  missing_skills: string[];
  tailoring_tips: string[];
  summary: string;
}

export interface ResearchSource {
  title: string;
  url: string;
}

export interface CompanyResearchBrief {
  company: string;
  role_title: string;
  salary_estimate: string;
  interview_difficulty: string;
  interview_rounds: string[];
  likely_questions: string[];
  prep_plan: string[];
  sources: ResearchSource[];
}

export interface JobApplicationRecord {
  id: string;
  resume_sha256: string;
  company: string;
  role_title: string;
  job_url: string | null;
  job_description: string;
  status: ApplicationStatus;
  fit_analysis: RoleFitAnalysis | null;
  research_brief: CompanyResearchBrief | null;
  notes: string;
  sheets_synced: boolean;
  applied_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface SheetsSyncInfo {
  synced: boolean;
  action?: string;
  reason?: string;
}

export interface AnalyzeApplicationResponse {
  status: string;
  application: JobApplicationRecord;
  sheets_sync: SheetsSyncInfo;
}

export interface ApplicationsListResponse {
  status: string;
  count: number;
  sheets_configured: boolean;
  applications: JobApplicationRecord[];
}

export interface UpdateApplicationResponse {
  status: string;
  application: JobApplicationRecord;
  sheets_sync: SheetsSyncInfo;
}

export interface ChatTurn {
  role: "user" | "assistant";
  content: string;
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    const errBody = (await res.json().catch(() => ({ detail: res.statusText }))) as {
      detail?: unknown;
    };
    throw new Error(String(errBody.detail ?? res.statusText));
  }
  return (await res.json()) as T;
}

export function analyzeApplication(payload: {
  resume_sha256: string;
  company: string;
  role_title: string;
  job_description: string;
  job_url?: string;
  status?: ApplicationStatus;
  resume_text?: string;
}): Promise<AnalyzeApplicationResponse> {
  return requestJson<AnalyzeApplicationResponse>(`${API_BASE_URL}/api/applications/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function listApplications(status?: ApplicationStatus): Promise<ApplicationsListResponse> {
  const query = status ? `?status=${encodeURIComponent(status)}` : "";
  return requestJson<ApplicationsListResponse>(`${API_BASE_URL}/api/applications${query}`);
}

export function getApplicationById(appId: string): Promise<{ status: string; application: JobApplicationRecord }> {
  return requestJson<{ status: string; application: JobApplicationRecord }>(
    `${API_BASE_URL}/api/applications/${encodeURIComponent(appId)}`
  );
}

export function updateApplication(
  appId: string,
  payload: { status?: ApplicationStatus; notes?: string; sync_to_sheets?: boolean }
): Promise<UpdateApplicationResponse> {
  return requestJson<UpdateApplicationResponse>(
    `${API_BASE_URL}/api/applications/${encodeURIComponent(appId)}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }
  );
}

export function deleteApplication(appId: string): Promise<{ status: string; deleted_id: string }> {
  return requestJson<{ status: string; deleted_id: string }>(
    `${API_BASE_URL}/api/applications/${encodeURIComponent(appId)}`,
    { method: "DELETE" }
  );
}

export function sendPrepChat(
  appId: string,
  question: string,
  history: ChatTurn[]
): Promise<{ status: string; application_id: string; answer: string }> {
  return requestJson<{ status: string; application_id: string; answer: string }>(
    `${API_BASE_URL}/api/applications/${encodeURIComponent(appId)}/chat`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, history }),
    }
  );
}
