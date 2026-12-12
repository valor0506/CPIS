import { useLocation, useParams, useNavigate, useSearchParams, Link } from "react-router-dom";
import { useEffect, useState } from "react";
import {
  analyzeApplication,
  API_BASE_URL,
  getApplicationById,
  sendPrepChat,
  updateApplication,
  type AgentRunResponse,
  type ApplicationStatus,
  type ChatTurn,
  type JobApplicationRecord,
  type UploadResumeResponse,
  type VectorMatchItem,
  type VectorSearchResponse,
} from "../lib/api";

type Tab = "phase1" | "phase2" | "phase3" | "phase4";

const TAB_LABELS: Record<Tab, string> = {
  phase1: "01 — Document Data",
  phase2: "02 — Vector Chunks",
  phase3: "03 — Agent Output",
  phase4: "04 — Role Research & Prep",
};

export function ResultsPage() {
  const { sha256 } = useParams();
  const { state } = useLocation();
  const [searchParams] = useSearchParams();
  const nav = useNavigate();

  const initialTabParam = searchParams.get("tab");
  const initialAppId = searchParams.get("appId");
  const initialTab: Tab =
    initialTabParam === "phase2" ||
    initialTabParam === "phase3" ||
    initialTabParam === "phase4"
      ? initialTabParam
      : "phase1";

  const initialResult = (state as { result?: UploadResumeResponse } | null)?.result ?? null;
  const [result, setResult] = useState<UploadResumeResponse | null>(initialResult);
  const [loadingDoc, setLoadingDoc] = useState(!initialResult && Boolean(sha256));
  const [docLoadError, setDocLoadError] = useState("");

  const [tab, setTab] = useState<Tab>(initialTab);
  const [agentResult, setAgentResult] = useState<AgentRunResponse | null>(
    initialResult?.extracted_data
      ? {
          status: "success",
          document_id: initialResult.sha256,
          is_resume: true,
          extracted_data: initialResult.extracted_data,
          validation_errors: [],
          revision_count: 1,
          matched_jobs: [],
        }
      : null
  );
  const [agentRunning, setAgentRunning] = useState(false);
  const [agentError, setAgentError] = useState("");
  const [chunkQuery, setChunkQuery] = useState("");
  const [chunkResults, setChunkResults] = useState<VectorMatchItem[] | null>(null);
  const [chunkError, setChunkError] = useState("");
  const [chunkSearching, setChunkSearching] = useState(false);

  // Stage 2: Target Role Research & Prep Chat state
  const [company, setCompany] = useState("");
  const [roleTitle, setRoleTitle] = useState("");
  const [jobUrl, setJobUrl] = useState("");
  const [jobDescription, setJobDescription] = useState("");
  const [researchRunning, setResearchRunning] = useState(false);
  const [researchError, setResearchError] = useState("");
  const [trackedApp, setTrackedApp] = useState<JobApplicationRecord | null>(null);
  const [statusSyncMsg, setStatusSyncMsg] = useState("");
  const [updatingStatus, setUpdatingStatus] = useState(false);

  const [chatInput, setChatInput] = useState("");
  const [chatHistory, setChatHistory] = useState<ChatTurn[]>([]);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState("");

  useEffect(() => {
    if (initialResult || !sha256) return;
    let cancelled = false;

    fetch(`${API_BASE_URL}/api/documents/${encodeURIComponent(sha256)}`)
      .then(async (res) => {
        if (!res.ok) {
          const errBody = await res.json().catch(() => ({ detail: res.statusText }));
          throw new Error(String((errBody as { detail?: unknown }).detail ?? res.statusText));
        }
        return (await res.json()) as UploadResumeResponse;
      })
      .then((data) => {
        if (cancelled) return;
        setResult(data);
        if (data.extracted_data) {
          setAgentResult({
            status: "success",
            document_id: data.sha256,
            is_resume: true,
            extracted_data: data.extracted_data,
            validation_errors: [],
            revision_count: 1,
            matched_jobs: [],
          });
        }
      })
      .catch((e: unknown) => {
        if (!cancelled) setDocLoadError(e instanceof Error ? e.message : "Failed to load document");
      })
      .finally(() => {
        if (!cancelled) setLoadingDoc(false);
      });

    return () => {
      cancelled = true;
    };
  }, [initialResult, sha256]);

  useEffect(() => {
    if (!initialAppId) return;
    let cancelled = false;
    getApplicationById(initialAppId)
      .then((res) => {
        if (cancelled) return;
        const app = res.application;
        setTrackedApp(app);
        setCompany(app.company);
        setRoleTitle(app.role_title);
        setJobUrl(app.job_url ?? "");
        setJobDescription(app.job_description);
      })
      .catch(() => {
        // Ignore missing app ID silently
      });
    return () => {
      cancelled = true;
    };
  }, [initialAppId]);

  if (loadingDoc) {
    return (
      <div style={{ minHeight: "calc(100vh - 62px)", background: "#0B0B0B", padding: "80px 48px" }}>
        <p style={{ fontSize: 11, color: "#888", letterSpacing: "0.12em", textTransform: "uppercase" as const, marginBottom: 16 }}>Loading Document</p>
        <p style={{ fontSize: 14, color: "#ccc", fontFamily: "JetBrains Mono, monospace" }}>Fetching {sha256} from storage...</p>
      </div>
    );
  }

  if (!result) {
    return (
      <div style={{ minHeight: "calc(100vh - 62px)", background: "#0B0B0B", padding: "80px 48px" }}>
        <p style={{ fontSize: 11, color: "#888", letterSpacing: "0.12em", textTransform: "uppercase" as const, marginBottom: 24 }}>No Data</p>
        <h1 style={{ fontSize: "clamp(2rem,4vw,4rem)", fontWeight: 900, letterSpacing: "-0.02em", marginBottom: 16 }}>No results to show.</h1>
        {docLoadError && (
          <p style={{ fontSize: 13, color: "#ef4444", fontFamily: "JetBrains Mono, monospace", marginBottom: 32 }}>
            {docLoadError}
          </p>
        )}
        <Link to="/upload" style={{ fontSize: 12, fontWeight: 700, letterSpacing: "0.1em", textTransform: "uppercase" as const, color: "#fff", textDecoration: "none", padding: "14px 28px", border: "1px solid #333" }}>
          &larr; Upload a Resume
        </Link>
      </div>
    );
  }

  const documentText = result.content_text || result.content_preview || "";

  const runAgent = async () => {
    if (!sha256 || !documentText) {
      setAgentError("Document text is missing; re-upload the resume first.");
      return;
    }
    setAgentRunning(true);
    setAgentError("");
    try {
      const res = await fetch(`${API_BASE_URL}/api/run-agent`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          document_id: sha256,
          document_content: documentText,
        }),
      });
      if (!res.ok) {
        const e = (await res.json().catch(() => ({ detail: res.statusText }))) as { detail?: unknown };
        throw new Error(String(e.detail ?? res.statusText));
      }
      setAgentResult((await res.json()) as AgentRunResponse);
    } catch (e: unknown) {
      setAgentError(e instanceof Error ? e.message : "Unknown error");
    } finally {
      setAgentRunning(false);
    }
  };

  const searchChunks = async () => {
    if (!chunkQuery.trim()) return;
    setChunkSearching(true);
    setChunkError("");
    try {
      const res = await fetch(`${API_BASE_URL}/api/vector-preview`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: chunkQuery, top_k: 5, sha256 }),
      });
      if (!res.ok) {
        const e = (await res.json().catch(() => ({ detail: res.statusText }))) as { detail?: unknown };
        throw new Error(String(e.detail ?? res.statusText));
      }
      const data = (await res.json()) as VectorSearchResponse;
      setChunkResults(data.matches ?? []);
    } catch (e: unknown) {
      setChunkResults([]);
      setChunkError(e instanceof Error ? e.message : "Vector search failed");
    } finally {
      setChunkSearching(false);
    }
  };

  const runRoleResearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!sha256 || !company.trim() || !roleTitle.trim() || !jobDescription.trim()) {
      setResearchError("Company, role title, and job description are required.");
      return;
    }
    setResearchRunning(true);
    setResearchError("");
    setStatusSyncMsg("");
    setChatHistory([]);
    try {
      const res = await analyzeApplication({
        resume_sha256: sha256,
        company: company.trim(),
        role_title: roleTitle.trim(),
        job_description: jobDescription.trim(),
        job_url: jobUrl.trim() || undefined,
        status: "researching",
        resume_text: documentText,
      });
      setTrackedApp(res.application);
      setStatusSyncMsg("Saved to Application Tracker as Researching.");
    } catch (err: unknown) {
      setResearchError(err instanceof Error ? err.message : "Role research failed");
    } finally {
      setResearchRunning(false);
    }
  };

  const changeTrackedStatus = async (nextStatus: ApplicationStatus) => {
    if (!trackedApp) return;
    setUpdatingStatus(true);
    setStatusSyncMsg("");
    try {
      const res = await updateApplication(trackedApp.id, { status: nextStatus });
      setTrackedApp(res.application);
      if (res.sheets_sync?.synced) {
        setStatusSyncMsg(`Marked ${nextStatus.toUpperCase()} and synced to Google Sheets.`);
      } else if (nextStatus === "applied") {
        setStatusSyncMsg(`Marked APPLIED in SQLite (${res.sheets_sync?.reason ?? "Sheets not configured"}).`);
      } else {
        setStatusSyncMsg(`Updated status to ${nextStatus.toUpperCase()}.`);
      }
    } catch (err: unknown) {
      setResearchError(err instanceof Error ? err.message : "Failed to update status");
    } finally {
      setUpdatingStatus(false);
    }
  };

  const askPrepCoach = async (questionText?: string) => {
    const q = (questionText ?? chatInput).trim();
    if (!trackedApp || !q) return;
    setChatLoading(true);
    setChatError("");
    const nextHistory: ChatTurn[] = [...chatHistory, { role: "user", content: q }];
    setChatHistory(nextHistory);
    if (!questionText) setChatInput("");
    try {
      const res = await sendPrepChat(trackedApp.id, q, chatHistory);
      setChatHistory([...nextHistory, { role: "assistant", content: res.answer }]);
    } catch (err: unknown) {
      setChatError(err instanceof Error ? err.message : "Prep chat failed");
    } finally {
      setChatLoading(false);
    }
  };

  const border = "1px solid #1a1a1a";
  const mono: React.CSSProperties = { fontFamily: "JetBrains Mono, monospace", fontSize: 12, color: "#888" };
  const kicker: React.CSSProperties = { fontSize: 11, fontWeight: 600, letterSpacing: "0.12em", textTransform: "uppercase" as const, color: "#888", marginBottom: 8 };
  const fieldStyle: React.CSSProperties = {
    width: "100%",
    background: "#111",
    border: "1px solid #222",
    color: "#fff",
    padding: "12px 16px",
    fontSize: 14,
    fontFamily: "Barlow, sans-serif",
    outline: "none",
  };

  const extracted = agentResult?.extracted_data ?? null;
  const fit = trackedApp?.fit_analysis ?? null;
  const brief = trackedApp?.research_brief ?? null;

  return (
    <div style={{ minHeight: "calc(100vh - 62px)", background: "#0B0B0B" }}>
      {/* Top meta */}
      <div style={{ padding: "32px 48px", borderBottom: border, display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap" as const, gap: 24 }}>
        <div>
          <p style={kicker}>Results — Document Processed</p>
          <p style={{ ...mono, color: "#fff", fontSize: 13, fontWeight: 600, marginTop: 4 }}>
            {sha256?.slice(0, 16)}...{sha256?.slice(-8)}
          </p>
        </div>
        <div style={{ display: "flex", gap: 32 }}>
          {[
            ["Chunks", String(result.total_chunks ?? "—")],
            ["Characters", String(result.content_length ?? "—")],
            ["Collection", String(result.collection ?? "cpis_documents")],
          ].map(([label, val]) => (
            <div key={label}>
              <p style={kicker}>{label}</p>
              <p style={{ fontSize: 20, fontWeight: 800 }}>{val}</p>
            </div>
          ))}
        </div>
        <div style={{ display: "flex", gap: 12 }}>
          <Link to="/applications" style={{ fontSize: 11, fontWeight: 700, letterSpacing: "0.12em", textTransform: "uppercase" as const, color: "#fff", border: "1px solid #333", textDecoration: "none", padding: "10px 20px" }}>
            Tracker &rarr;
          </Link>
          <button onClick={() => nav("/upload")} style={{ fontSize: 11, fontWeight: 700, letterSpacing: "0.12em", textTransform: "uppercase" as const, background: "transparent", color: "#888", border: "1px solid #222", cursor: "pointer", padding: "10px 20px" }}>
            &larr; Upload Another
          </button>
        </div>
      </div>

      {/* Tabs */}
      <div style={{ display: "flex", borderBottom: border, overflowX: "auto" as const }}>
        {(Object.keys(TAB_LABELS) as Tab[]).map((t) => (
          <button key={t} onClick={() => setTab(t)} style={{
            padding: "20px 32px", borderRight: border,
            fontSize: 12, fontWeight: 700, letterSpacing: "0.08em", textTransform: "uppercase" as const,
            background: "transparent", color: tab === t ? "#fff" : "#555",
            border: "none", borderBottom: tab === t ? "2px solid #2200FF" : "2px solid transparent",
            cursor: "pointer", whiteSpace: "nowrap" as const,
          }}>
            {TAB_LABELS[t]}
          </button>
        ))}
      </div>

      <div style={{ padding: "48px 48px" }}>
        {/* Phase 1 */}
        {tab === "phase1" && (
          <div style={{ maxWidth: 900 }}>
            <h2 style={{ fontSize: "clamp(2rem,3vw,3.5rem)", fontWeight: 900, letterSpacing: "-0.02em", marginBottom: 48 }}>Document structure extracted.</h2>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1px", background: "#1a1a1a" }}>
              {([
                ["SHA-256 Fingerprint", String(result.sha256 ?? "—")],
                ["Filename", String(result.filename ?? "—")],
                ["File Size", result.file_size_bytes != null ? `${(result.file_size_bytes / 1024).toFixed(1)} KB` : "—"],
                ["Pages", result.page_count != null ? String(result.page_count) : "—"],
                ["Character Count", String(result.content_length ?? "—")],
                ["Chunk Count", String(result.total_chunks ?? "—")],
              ] as [string, string][]).map(([label, val]) => (
                <div key={label} style={{ background: "#0B0B0B", padding: "24px 28px" }}>
                  <p style={{ ...kicker, marginBottom: 8 }}>{label}</p>
                  <p style={{ ...mono, color: "#fff", wordBreak: "break-all" as const }}>{val}</p>
                </div>
              ))}
            </div>
            {Boolean(documentText) && (
              <div style={{ marginTop: 40 }}>
                <p style={{ ...kicker, marginBottom: 16 }}>Extracted &amp; Sanitized Text (first 1200 chars)</p>
                <div style={{ background: "#0f0f0f", border, padding: "24px", ...mono, lineHeight: 1.8, whiteSpace: "pre-wrap" as const }}>
                  {documentText.slice(0, 1200)}{documentText.length > 1200 ? "\n\n[... truncated]" : ""}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Phase 2 */}
        {tab === "phase2" && (
          <div style={{ maxWidth: 900 }}>
            <h2 style={{ fontSize: "clamp(2rem,3vw,3.5rem)", fontWeight: 900, letterSpacing: "-0.02em", marginBottom: 16 }}>Chunks indexed in ChromaDB.</h2>
            <p style={{ fontSize: 14, color: "#888", marginBottom: 48 }}>{String(result.total_chunks ?? 0)} chunks stored — test semantic search below.</p>
            <div style={{ display: "flex", gap: 0, marginBottom: 8 }}>
              <input value={chunkQuery} onChange={(e) => setChunkQuery(e.target.value)} onKeyDown={(e) => e.key === "Enter" && searchChunks()}
                placeholder="Type a query — e.g. 'Python experience'"
                style={{ flex: 1, background: "#111", border: "1px solid #222", borderRight: "none", color: "#fff", padding: "14px 20px", fontSize: 14, fontFamily: "Barlow, sans-serif", outline: "none" }}
              />
              <button onClick={searchChunks} disabled={chunkSearching} style={{ background: "#2200FF", color: "#fff", border: "none", cursor: "pointer", padding: "14px 28px", fontSize: 12, fontWeight: 700, letterSpacing: "0.1em", textTransform: "uppercase" as const }}>
                {chunkSearching ? "..." : "Search"}
              </button>
            </div>
            <p style={{ fontSize: 11, color: "#555", marginBottom: 40 }}>Cosine similarity lookup against the indexed document chunks.</p>
            {chunkError && <p style={{ fontSize: 13, color: "#ef4444", fontFamily: "JetBrains Mono, monospace", marginBottom: 24 }}>Error: {chunkError}</p>}
            {chunkResults?.length === 0 && !chunkError && <p style={{ fontSize: 13, color: "#888" }}>No results returned.</p>}
            {chunkResults?.map((r, i) => (
              <div key={r.id || i} style={{ borderTop: "1px solid #1a1a1a", paddingTop: 24, marginBottom: 24 }}>
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 12 }}>
                  <p style={{ fontSize: 11, fontWeight: 700, letterSpacing: "0.08em", textTransform: "uppercase" as const, color: "#2200FF" }}>
                    Chunk #{i + 1} {r.metadata?.chunk_index != null ? `(index ${String(r.metadata.chunk_index)})` : ""}
                  </p>
                  <p style={{ ...mono, color: "#888" }}>
                    Score: {typeof r.score === "number" ? r.score.toFixed(4) : typeof r.distance === "number" ? (1 - r.distance).toFixed(4) : "—"}
                  </p>
                </div>
                <p style={{ ...mono, lineHeight: 1.8, whiteSpace: "pre-wrap" as const, color: "#ccc" }}>
                  {r.text.slice(0, 400)}
                </p>
              </div>
            ))}
          </div>
        )}

        {/* Phase 3 */}
        {tab === "phase3" && (
          <div style={{ maxWidth: 900 }}>
            <h2 style={{ fontSize: "clamp(2rem,3vw,3.5rem)", fontWeight: 900, letterSpacing: "-0.02em", marginBottom: 16 }}>Agentic extraction &amp; matching.</h2>
            <p style={{ fontSize: 14, color: "#888", marginBottom: 40 }}>LangGraph pipeline: classify &rarr; extract &rarr; validate (with self-correction) &rarr; match. Up to 3 revision cycles.</p>
            {!agentResult && !agentRunning && (
              <button onClick={runAgent} style={{ background: "#2200FF", color: "#fff", border: "none", cursor: "pointer", fontSize: 12, fontWeight: 700, letterSpacing: "0.12em", textTransform: "uppercase" as const, padding: "16px 40px", marginBottom: 48 }}>
                Execute Agent Workflow &rarr;
              </button>
            )}
            {agentRunning && (
              <div style={{ marginBottom: 48 }}>
                <p style={kicker}>Agent running...</p>
                <div style={{ background: "#1a1a1a", height: 2, width: 400, marginTop: 12 }}>
                  <div style={{ background: "#2200FF", height: "100%", width: "60%" }} />
                </div>
              </div>
            )}
            {agentError && <p style={{ fontSize: 13, color: "#ef4444", fontFamily: "JetBrains Mono, monospace", marginBottom: 24 }}>Error: {agentError}</p>}
            {agentResult && (
              <>
                <div style={{ display: "flex", gap: 32, marginBottom: 32, padding: "20px 24px", border }}>
                  <div>
                    <p style={kicker}>Classification</p>
                    <p style={{ fontSize: 15, fontWeight: 700, color: agentResult.is_resume ? "#22c55e" : "#ef4444" }}>
                      {agentResult.is_resume ? "Valid Resume" : "Not a Resume"}
                    </p>
                  </div>
                  <div>
                    <p style={kicker}>Revision Cycles</p>
                    <p style={{ fontSize: 15, fontWeight: 700 }}>{agentResult.revision_count}</p>
                  </div>
                  <div>
                    <p style={kicker}>Validation Errors</p>
                    <p style={{ fontSize: 15, fontWeight: 700, color: agentResult.validation_errors.length ? "#f59e0b" : "#22c55e" }}>
                      {agentResult.validation_errors.length}
                    </p>
                  </div>
                </div>

                {agentResult.validation_errors.length > 0 && (
                  <div style={{ marginBottom: 32, padding: "16px 20px", border: "1px solid #5c3a00", background: "rgba(245, 158, 11, 0.06)" }}>
                    <p style={{ ...kicker, color: "#f59e0b" }}>Remaining Validation Warnings</p>
                    {agentResult.validation_errors.map((err, idx) => (
                      <p key={idx} style={{ ...mono, color: "#fbbf24" }}>• {err}</p>
                    ))}
                  </div>
                )}

                {extracted && (
                  <div style={{ marginBottom: 48 }}>
                    <p style={{ ...kicker, marginBottom: 16 }}>Extracted Candidate Profile</p>
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1px", background: "#1a1a1a", marginBottom: 24 }}>
                      {([
                        ["Name", extracted.personal_info?.name ?? "—"],
                        ["Email", extracted.personal_info?.email ?? "—"],
                        ["Phone", extracted.personal_info?.phone ?? "—"],
                        ["Location", extracted.personal_info?.location ?? "—"],
                      ] as [string, string][]).map(([k, v]) => (
                        <div key={k} style={{ background: "#0B0B0B", padding: "20px 24px" }}>
                          <p style={{ fontSize: 10, fontWeight: 700, letterSpacing: "0.12em", textTransform: "uppercase" as const, color: "#555", marginBottom: 6 }}>{k}</p>
                          <p style={{ fontSize: 13, color: "#fff", fontFamily: "JetBrains Mono, monospace", wordBreak: "break-all" as const }}>{v}</p>
                        </div>
                      ))}
                    </div>

                    {extracted.skills.length > 0 && (
                      <div style={{ marginBottom: 24 }}>
                        <p style={{ ...kicker, marginBottom: 12 }}>Extracted Skills ({extracted.skills.length})</p>
                        <div style={{ display: "flex", flexWrap: "wrap" as const, gap: 8 }}>
                          {extracted.skills.map((skill) => (
                            <span key={skill} style={{ border: "1px solid #222", padding: "6px 12px", fontSize: 12, fontFamily: "JetBrains Mono, monospace", color: "#ddd" }}>
                              {skill}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}

                    {extracted.experience.length > 0 && (
                      <div style={{ marginBottom: 24 }}>
                        <p style={{ ...kicker, marginBottom: 12 }}>Experience</p>
                        {extracted.experience.map((exp, idx) => (
                          <div key={idx} style={{ borderTop: border, padding: "16px 0" }}>
                            <p style={{ fontSize: 15, fontWeight: 700 }}>
                              {exp.job_title ?? "Role"} {exp.company ? `— ${exp.company}` : ""}
                            </p>
                            {exp.duration && <p style={{ ...mono, marginTop: 4 }}>{exp.duration}</p>}
                            {exp.description && <p style={{ fontSize: 13, color: "#aaa", marginTop: 8, lineHeight: 1.6 }}>{exp.description}</p>}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                <div style={{ borderTop: border, paddingTop: 24 }}>
                  <p style={{ fontSize: 13, color: "#888", marginBottom: 16 }}>
                    Ready to match this resume against a real target company &amp; role?
                  </p>
                  <button
                    onClick={() => setTab("phase4")}
                    style={{ background: "#2200FF", color: "#fff", border: "none", cursor: "pointer", fontSize: 12, fontWeight: 700, letterSpacing: "0.12em", textTransform: "uppercase" as const, padding: "12px 24px" }}
                  >
                    Open Role Research &amp; Prep &rarr;
                  </button>
                </div>
              </>
            )}
          </div>
        )}

        {/* Phase 4 / Stage 2 */}
        {tab === "phase4" && (
          <div style={{ maxWidth: 960 }}>
            <h2 style={{ fontSize: "clamp(2rem,3vw,3.5rem)", fontWeight: 900, letterSpacing: "-0.02em", marginBottom: 12 }}>
              Target role research &amp; interview prep.
            </h2>
            <p style={{ fontSize: 14, color: "#888", marginBottom: 40, lineHeight: 1.6 }}>
              Enter a company and role you&apos;re considering. CPIS scores your resume fit, searches the web for compensation, interview difficulty, and likely questions, then lets you track it as Researching or Applied.
            </p>

            {/* Target Role Input Form */}
            <form onSubmit={runRoleResearch} style={{ border, padding: 28, marginBottom: 40, background: "#0e0e0e" }}>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16, marginBottom: 16 }}>
                <div>
                  <label style={kicker}>Company *</label>
                  <input
                    value={company}
                    onChange={(e) => setCompany(e.target.value)}
                    placeholder="e.g. Stripe, Google, Anthropic"
                    style={fieldStyle}
                    required
                  />
                </div>
                <div>
                  <label style={kicker}>Role Title *</label>
                  <input
                    value={roleTitle}
                    onChange={(e) => setRoleTitle(e.target.value)}
                    placeholder="e.g. Backend Engineer, SDE II"
                    style={fieldStyle}
                    required
                  />
                </div>
              </div>
              <div style={{ marginBottom: 16 }}>
                <label style={kicker}>Job Posting URL (optional)</label>
                <input
                  value={jobUrl}
                  onChange={(e) => setJobUrl(e.target.value)}
                  placeholder="https://..."
                  style={fieldStyle}
                />
              </div>
              <div style={{ marginBottom: 20 }}>
                <label style={kicker}>Job Description / Requirements *</label>
                <textarea
                  value={jobDescription}
                  onChange={(e) => setJobDescription(e.target.value)}
                  placeholder="Paste the job description, skills, and responsibilities here..."
                  rows={6}
                  style={{ ...fieldStyle, resize: "vertical" as const, lineHeight: 1.6 }}
                  required
                />
              </div>
              <button
                type="submit"
                disabled={researchRunning}
                style={{
                  background: "#2200FF",
                  color: "#fff",
                  border: "none",
                  cursor: researchRunning ? "wait" : "pointer",
                  fontSize: 12,
                  fontWeight: 700,
                  letterSpacing: "0.12em",
                  textTransform: "uppercase" as const,
                  padding: "14px 32px",
                }}
              >
                {researchRunning ? "Researching Company & Analyzing Fit..." : "Research Role & Analyze Fit →"}
              </button>
            </form>

            {researchError && (
              <p style={{ ...mono, color: "#ef4444", marginBottom: 24 }}>Error: {researchError}</p>
            )}
            {statusSyncMsg && (
              <p style={{ ...mono, color: "#22c55e", marginBottom: 24 }}>{statusSyncMsg}</p>
            )}

            {trackedApp && fit && brief && (
              <div>
                {/* Top Summary & Status Actions */}
                <div style={{ border, padding: 28, marginBottom: 32, display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap" as const, gap: 24 }}>
                  <div style={{ display: "flex", gap: 40, flexWrap: "wrap" as const }}>
                    <div>
                      <p style={kicker}>Fit Score</p>
                      <p style={{ fontSize: 32, fontWeight: 900, color: "#2200FF" }}>
                        {Math.round(fit.fit_score * 100)}%
                      </p>
                    </div>
                    <div>
                      <p style={kicker}>Salary Estimate</p>
                      <p style={{ fontSize: 16, fontWeight: 700, color: "#fff", maxWidth: 240 }}>
                        {brief.salary_estimate}
                      </p>
                    </div>
                    <div>
                      <p style={kicker}>Difficulty</p>
                      <p style={{ fontSize: 16, fontWeight: 700, color: "#f59e0b", maxWidth: 240 }}>
                        {brief.interview_difficulty}
                      </p>
                    </div>
                  </div>

                  <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
                    <button
                      type="button"
                      disabled={updatingStatus}
                      onClick={() => changeTrackedStatus("researching")}
                      style={{
                        background: trackedApp.status === "researching" ? "#fff" : "transparent",
                        color: trackedApp.status === "researching" ? "#0B0B0B" : "#888",
                        border: "1px solid #333",
                        padding: "12px 20px",
                        fontSize: 11,
                        fontWeight: 700,
                        letterSpacing: "0.1em",
                        textTransform: "uppercase" as const,
                        cursor: "pointer",
                      }}
                    >
                      {trackedApp.status === "researching" ? "✓ Researching" : "Just Researching"}
                    </button>
                    <button
                      type="button"
                      disabled={updatingStatus}
                      onClick={() => changeTrackedStatus("applied")}
                      style={{
                        background: trackedApp.status === "applied" ? "#22c55e" : "#2200FF",
                        color: trackedApp.status === "applied" ? "#0B0B0B" : "#fff",
                        border: "none",
                        padding: "12px 24px",
                        fontSize: 11,
                        fontWeight: 800,
                        letterSpacing: "0.1em",
                        textTransform: "uppercase" as const,
                        cursor: "pointer",
                      }}
                    >
                      {trackedApp.status === "applied" ? "✓ Applied" : "Mark as Applied →"}
                    </button>
                  </div>
                </div>

                {/* Fit Summary & Skill Gaps */}
                <div style={{ marginBottom: 40 }}>
                  <p style={kicker}>Fit Assessment</p>
                  <p style={{ fontSize: 15, color: "#ddd", lineHeight: 1.7, marginBottom: 24 }}>{fit.summary}</p>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 24 }}>
                    <div style={{ border, padding: 24 }}>
                      <p style={{ ...kicker, color: "#22c55e" }}>Matching Skills ({fit.matching_skills.length})</p>
                      <div style={{ display: "flex", flexWrap: "wrap" as const, gap: 8 }}>
                        {fit.matching_skills.map((s) => (
                          <span key={s} style={{ border: "1px solid #1e4620", padding: "5px 10px", ...mono, color: "#86efac" }}>
                            {s}
                          </span>
                        ))}
                      </div>
                    </div>
                    <div style={{ border, padding: 24 }}>
                      <p style={{ ...kicker, color: "#f59e0b" }}>Missing Skills / Gaps ({fit.missing_skills.length})</p>
                      <div style={{ display: "flex", flexWrap: "wrap" as const, gap: 8 }}>
                        {fit.missing_skills.map((s) => (
                          <span key={s} style={{ border: "1px solid #5c3a00", padding: "5px 10px", ...mono, color: "#fcd34d" }}>
                            {s}
                          </span>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>

                {/* Tailoring Tips & Interview Brief */}
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 24, marginBottom: 40 }}>
                  <div style={{ border, padding: 24 }}>
                    <p style={kicker}>Typical Interview Rounds</p>
                    <ol style={{ paddingLeft: 18, color: "#ccc", fontSize: 14, lineHeight: 1.8 }}>
                      {brief.interview_rounds.map((r, i) => (
                        <li key={i}>{r}</li>
                      ))}
                    </ol>
                  </div>
                  <div style={{ border, padding: 24 }}>
                    <p style={kicker}>Resume Tailoring Tips</p>
                    <ul style={{ paddingLeft: 18, color: "#ccc", fontSize: 14, lineHeight: 1.8 }}>
                      {fit.tailoring_tips.map((t, i) => (
                        <li key={i}>{t}</li>
                      ))}
                    </ul>
                  </div>
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 24, marginBottom: 40 }}>
                  <div style={{ border, padding: 24 }}>
                    <p style={kicker}>Likely Interview Questions</p>
                    <ul style={{ paddingLeft: 18, color: "#ddd", fontSize: 14, lineHeight: 1.8 }}>
                      {brief.likely_questions.map((q, i) => (
                        <li key={i} style={{ marginBottom: 8 }}>{q}</li>
                      ))}
                    </ul>
                  </div>
                  <div style={{ border, padding: 24 }}>
                    <p style={kicker}>Prioritized Prep Plan</p>
                    <ol style={{ paddingLeft: 18, color: "#ddd", fontSize: 14, lineHeight: 1.8 }}>
                      {brief.prep_plan.map((p, i) => (
                        <li key={i} style={{ marginBottom: 8 }}>{p}</li>
                      ))}
                    </ol>
                  </div>
                </div>

                {brief.sources.length > 0 && (
                  <div style={{ marginBottom: 40, borderTop: border, paddingTop: 24 }}>
                    <p style={kicker}>Web Grounding Sources</p>
                    <div style={{ display: "flex", flexWrap: "wrap" as const, gap: 12 }}>
                      {brief.sources.map((src, idx) => (
                        <a
                          key={idx}
                          href={src.url}
                          target="_blank"
                          rel="noreferrer"
                          style={{ ...mono, color: "#93c5fd", border: "1px solid #1e293b", padding: "6px 12px", textDecoration: "none" }}
                        >
                          {src.title} &nearr;
                        </a>
                      ))}
                    </div>
                  </div>
                )}

                {/* Prep Coach Q&A Chat */}
                <div style={{ border, padding: 28, background: "#0e0e0e" }}>
                  <p style={kicker}>Prep Coach Q&amp;A (Grounded in Your Resume + Role Brief)</p>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" as const, marginBottom: 20 }}>
                    {[
                      "Ask me 3 tough interview questions for this role",
                      "How should I explain my missing skills?",
                      "Give me a 30-second pitch tailored to this role",
                    ].map((promptChip) => (
                      <button
                        key={promptChip}
                        type="button"
                        disabled={chatLoading}
                        onClick={() => askPrepCoach(promptChip)}
                        style={{
                          background: "transparent",
                          color: "#aaa",
                          border: "1px solid #2a2a2a",
                          padding: "6px 12px",
                          fontSize: 11,
                          cursor: "pointer",
                        }}
                      >
                        {promptChip}
                      </button>
                    ))}
                  </div>

                  {chatHistory.length > 0 && (
                    <div style={{ marginBottom: 20, maxHeight: 340, overflowY: "auto" as const, display: "flex", flexDirection: "column" as const, gap: 12 }}>
                      {chatHistory.map((turn, idx) => (
                        <div
                          key={idx}
                          style={{
                            padding: "14px 18px",
                            border,
                            background: turn.role === "user" ? "#141428" : "#111",
                          }}
                        >
                          <p style={{ ...kicker, marginBottom: 6, color: turn.role === "user" ? "#93c5fd" : "#22c55e" }}>
                            {turn.role === "user" ? "You" : "CPIS Prep Coach"}
                          </p>
                          <p style={{ fontSize: 14, color: "#e5e5e5", lineHeight: 1.7, whiteSpace: "pre-wrap" as const }}>
                            {turn.content}
                          </p>
                        </div>
                      ))}
                    </div>
                  )}

                  {chatError && (
                    <p style={{ ...mono, color: "#ef4444", marginBottom: 12 }}>Error: {chatError}</p>
                  )}

                  <div style={{ display: "flex", gap: 0 }}>
                    <input
                      value={chatInput}
                      onChange={(e) => setChatInput(e.target.value)}
                      onKeyDown={(e) => e.key === "Enter" && askPrepCoach()}
                      placeholder="Ask anything about preparing for this company & role..."
                      style={{ ...fieldStyle, flex: 1, borderRight: "none" }}
                    />
                    <button
                      type="button"
                      disabled={chatLoading}
                      onClick={() => askPrepCoach()}
                      style={{
                        background: "#2200FF",
                        color: "#fff",
                        border: "none",
                        cursor: "pointer",
                        padding: "0 24px",
                        fontSize: 12,
                        fontWeight: 700,
                        letterSpacing: "0.1em",
                        textTransform: "uppercase" as const,
                      }}
                    >
                      {chatLoading ? "..." : "Ask"}
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
