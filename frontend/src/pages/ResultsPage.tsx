import { useLocation, useParams, useNavigate, Link } from "react-router-dom";
import { useEffect, useState } from "react";
import {
  API_BASE_URL,
  type AgentRunResponse,
  type UploadResumeResponse,
  type VectorMatchItem,
  type VectorSearchResponse,
} from "../lib/api";

type Tab = "phase1" | "phase2" | "phase3";

const TAB_LABELS: Record<Tab, string> = {
  phase1: "01 — Document Data",
  phase2: "02 — Vector Chunks",
  phase3: "03 — Agent Output",
};

export function ResultsPage() {
  const { sha256 } = useParams();
  const { state } = useLocation();
  const nav = useNavigate();

  const initialResult = (state as { result?: UploadResumeResponse } | null)?.result ?? null;
  const [result, setResult] = useState<UploadResumeResponse | null>(initialResult);
  const [loadingDoc, setLoadingDoc] = useState(!initialResult && Boolean(sha256));
  const [docLoadError, setDocLoadError] = useState("");

  const [tab, setTab] = useState<Tab>("phase1");
  const [agentResult, setAgentResult] = useState<AgentRunResponse | null>(null);
  const [agentRunning, setAgentRunning] = useState(false);
  const [agentError, setAgentError] = useState("");
  const [chunkQuery, setChunkQuery] = useState("");
  const [chunkResults, setChunkResults] = useState<VectorMatchItem[] | null>(null);
  const [chunkError, setChunkError] = useState("");
  const [chunkSearching, setChunkSearching] = useState(false);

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
        if (!cancelled) setResult(data);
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

  if (loadingDoc) {
    return (
      <div style={{ minHeight: "calc(100vh - 62px)", background: "#0B0B0B", padding: "80px 48px" }}>
        <p style={{ fontSize: 11, color: "#888", letterSpacing: "0.12em", textTransform: "uppercase" as const, marginBottom: 16 }}>Loading Document</p>
        <p style={{ fontSize: 14, color: "#ccc", fontFamily: "JetBrains Mono, monospace" }}>Fetching {sha256} from ChromaDB...</p>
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

  const border = "1px solid #1a1a1a";
  const mono: React.CSSProperties = { fontFamily: "JetBrains Mono, monospace", fontSize: 12, color: "#888" };
  const kicker: React.CSSProperties = { fontSize: 11, fontWeight: 600, letterSpacing: "0.12em", textTransform: "uppercase" as const, color: "#888", marginBottom: 8 };

  const extracted = agentResult?.extracted_data ?? null;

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
        <button onClick={() => nav("/upload")} style={{ fontSize: 11, fontWeight: 700, letterSpacing: "0.12em", textTransform: "uppercase" as const, background: "transparent", color: "#888", border: "1px solid #222", cursor: "pointer", padding: "10px 20px" }}>
          &larr; Upload Another
        </button>
      </div>

      {/* Tabs */}
      <div style={{ display: "flex", borderBottom: border }}>
        {(Object.keys(TAB_LABELS) as Tab[]).map((t) => (
          <button key={t} onClick={() => setTab(t)} style={{
            padding: "20px 32px", borderRight: border,
            fontSize: 12, fontWeight: 700, letterSpacing: "0.08em", textTransform: "uppercase" as const,
            background: "transparent", color: tab === t ? "#fff" : "#555",
            border: "none", borderBottom: tab === t ? "2px solid #2200FF" : "2px solid transparent",
            cursor: "pointer",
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

                {agentResult.matched_jobs.length > 0 ? (
                  <div>
                    <p style={{ ...kicker, marginBottom: 24 }}>Matched Roles — Ranked by Relevance</p>
                    {agentResult.matched_jobs.map((job, i) => (
                      <div key={job.job_id || i} style={{ borderTop: border, padding: "28px 0", display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 24 }}>
                        <div>
                          <p style={{ fontSize: 18, fontWeight: 800, marginBottom: 8 }}>{job.job_title ?? "Matched Role"}</p>
                          <p style={{ fontSize: 13, color: "#888", marginBottom: 8 }}>{job.company ?? ""}</p>
                          {job.explanation && <p style={{ fontSize: 13, color: "#ccc", lineHeight: 1.6 }}>{job.explanation}</p>}
                        </div>
                        <div style={{ textAlign: "right" as const, flexShrink: 0 }}>
                          <p style={{ fontSize: 28, fontWeight: 900, color: "#2200FF" }}>
                            {`${Math.round(job.score * 100)}%`}
                          </p>
                          <p style={{ fontSize: 11, color: "#555", letterSpacing: "0.08em", textTransform: "uppercase" as const }}>match</p>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p style={{ fontSize: 13, color: "#666", borderTop: border, paddingTop: 24 }}>
                    No indexed jobs found in ChromaDB collection &ldquo;jobs&rdquo; yet.
                  </p>
                )}

                <details style={{ marginTop: 48, borderTop: border, paddingTop: 24 }}>
                  <summary style={{ fontSize: 11, fontWeight: 700, letterSpacing: "0.12em", textTransform: "uppercase" as const, color: "#888", cursor: "pointer", marginBottom: 16 }}>
                    View Raw Agent Response
                  </summary>
                  <pre style={{ background: "#0f0f0f", border, padding: 24, fontSize: 11, fontFamily: "JetBrains Mono, monospace", color: "#888", overflowX: "auto" as const, lineHeight: 1.8 }}>
                    {JSON.stringify(agentResult, null, 2)}
                  </pre>
                </details>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
