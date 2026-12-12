import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  deleteApplication,
  listApplications,
  updateApplication,
  type ApplicationStatus,
  type JobApplicationRecord,
} from "../lib/api";

const STATUS_OPTIONS: ApplicationStatus[] = [
  "researching",
  "applied",
  "interviewing",
  "offer",
  "rejected",
];

const STATUS_COLORS: Record<ApplicationStatus, string> = {
  researching: "#888",
  applied: "#2200FF",
  interviewing: "#f59e0b",
  offer: "#22c55e",
  rejected: "#ef4444",
};

export function ApplicationsPage() {
  const [applications, setApplications] = useState<JobApplicationRecord[]>([]);
  const [sheetsConfigured, setSheetsConfigured] = useState(false);
  const [filter, setFilter] = useState<ApplicationStatus | "all">("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [syncNotice, setSyncNotice] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);

  const fetchApps = (statusFilter: ApplicationStatus | "all") => {
    setLoading(true);
    setError("");
    listApplications(statusFilter === "all" ? undefined : statusFilter)
      .then((res) => {
        setApplications(res.applications);
        setSheetsConfigured(res.sheets_configured);
      })
      .catch((e: unknown) => {
        setError(e instanceof Error ? e.message : "Failed to load applications");
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    let cancelled = false;
    listApplications(filter === "all" ? undefined : filter)
      .then((res) => {
        if (!cancelled) {
          setApplications(res.applications);
          setSheetsConfigured(res.sheets_configured);
        }
      })
      .catch((e: unknown) => {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : "Failed to load applications");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [filter]);

  const handleStatusChange = async (app: JobApplicationRecord, nextStatus: ApplicationStatus) => {
    setBusyId(app.id);
    setSyncNotice("");
    try {
      const res = await updateApplication(app.id, { status: nextStatus });
      setApplications((prev) =>
        prev.map((item) => (item.id === app.id ? res.application : item))
      );
      if (res.sheets_sync?.synced) {
        setSyncNotice(`Synced "${app.company} — ${app.role_title}" to Google Sheets.`);
      } else if (nextStatus === "applied" && res.sheets_sync?.reason) {
        setSyncNotice(`Saved locally in SQLite (${res.sheets_sync.reason}).`);
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to update status");
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (appId: string) => {
    setBusyId(appId);
    try {
      await deleteApplication(appId);
      setApplications((prev) => prev.filter((item) => item.id !== appId));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to delete application");
    } finally {
      setBusyId(null);
    }
  };

  const border = "1px solid #1a1a1a";
  const mono: React.CSSProperties = { fontFamily: "JetBrains Mono, monospace", fontSize: 12 };
  const kicker: React.CSSProperties = {
    fontSize: 11,
    fontWeight: 600,
    letterSpacing: "0.12em",
    textTransform: "uppercase" as const,
    color: "#888",
    marginBottom: 8,
  };

  const researchingCount = applications.filter((a) => a.status === "researching").length;
  const appliedCount = applications.filter((a) => a.status === "applied").length;

  return (
    <div style={{ minHeight: "calc(100vh - 62px)", background: "#0B0B0B", padding: "64px 48px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", flexWrap: "wrap" as const, gap: 24, marginBottom: 48 }}>
        <div>
          <p style={kicker}>Stage 2 — Application Pipeline Tracker</p>
          <h1 style={{ fontSize: "clamp(2.5rem,4.5vw,4.5rem)", fontWeight: 900, lineHeight: 1.0, letterSpacing: "-0.02em" }}>
            Tracked Roles.
          </h1>
        </div>
        <div style={{ display: "flex", gap: 32, alignItems: "center" }}>
          <div>
            <p style={kicker}>Researching</p>
            <p style={{ fontSize: 22, fontWeight: 800 }}>{researchingCount}</p>
          </div>
          <div>
            <p style={kicker}>Applied</p>
            <p style={{ fontSize: 22, fontWeight: 800, color: "#2200FF" }}>{appliedCount}</p>
          </div>
          <div>
            <p style={kicker}>Google Sheets</p>
            <p style={{ ...mono, color: sheetsConfigured ? "#22c55e" : "#888" }}>
              {sheetsConfigured ? "Connected" : "Local SQLite Only"}
            </p>
          </div>
          <Link to="/upload" style={{
            background: "#2200FF",
            color: "#fff",
            textDecoration: "none",
            fontSize: 11,
            fontWeight: 700,
            letterSpacing: "0.12em",
            textTransform: "uppercase" as const,
            padding: "12px 22px",
          }}>
            + New Analysis
          </Link>
        </div>
      </div>

      {/* Filter Bar */}
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" as const, marginBottom: 32, borderBottom: border, paddingBottom: 20 }}>
        {(["all", ...STATUS_OPTIONS] as const).map((status) => (
          <button
            key={status}
            onClick={() => {
              setLoading(true);
              setFilter(status);
            }}
            style={{
              background: filter === status ? "#fff" : "transparent",
              color: filter === status ? "#0B0B0B" : "#888",
              border: "1px solid #222",
              cursor: "pointer",
              padding: "8px 16px",
              fontSize: 11,
              fontWeight: 700,
              letterSpacing: "0.1em",
              textTransform: "uppercase" as const,
            }}
          >
            {status}
          </button>
        ))}
        <button
          onClick={() => fetchApps(filter)}
          style={{
            marginLeft: "auto",
            background: "transparent",
            color: "#888",
            border: "1px solid #222",
            cursor: "pointer",
            padding: "8px 16px",
            fontSize: 11,
            fontWeight: 700,
            letterSpacing: "0.1em",
            textTransform: "uppercase" as const,
          }}
        >
          Refresh
        </button>
      </div>

      {syncNotice && (
        <p style={{ ...mono, color: "#22c55e", marginBottom: 20 }}>{syncNotice}</p>
      )}
      {error && (
        <p style={{ ...mono, color: "#ef4444", marginBottom: 20 }}>Error: {error}</p>
      )}

      {loading ? (
        <p style={{ ...mono, color: "#888" }}>Loading tracked applications...</p>
      ) : applications.length === 0 ? (
        <div style={{ border, padding: "48px 32px", maxWidth: 640 }}>
          <p style={{ fontSize: 18, fontWeight: 700, marginBottom: 12 }}>No applications tracked yet.</p>
          <p style={{ fontSize: 14, color: "#888", marginBottom: 24, lineHeight: 1.6 }}>
            Upload a resume and run Stage 2 Role Research in the &ldquo;04 — Role Research &amp; Prep&rdquo; tab to save roles as Researching or Applied.
          </p>
          <Link to="/upload" style={{ fontSize: 12, fontWeight: 700, letterSpacing: "0.1em", textTransform: "uppercase" as const, color: "#fff", textDecoration: "none", padding: "12px 24px", border: "1px solid #333" }}>
            Upload Resume &rarr;
          </Link>
        </div>
      ) : (
        <div style={{ overflowX: "auto" as const, border }}>
          <table style={{ width: "100%", borderCollapse: "collapse" as const, textAlign: "left" as const }}>
            <thead>
              <tr style={{ borderBottom: border, background: "#0f0f0f" }}>
                {["Company & Role", "Fit %", "Salary Estimate", "Difficulty", "Status", "Sheets", "Applied Date", "Actions"].map((col) => (
                  <th key={col} style={{ padding: "16px 20px", fontSize: 10, fontWeight: 700, letterSpacing: "0.12em", textTransform: "uppercase" as const, color: "#888" }}>
                    {col}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {applications.map((app) => (
                <tr key={app.id} style={{ borderBottom: border }}>
                  <td style={{ padding: "18px 20px" }}>
                    <p style={{ fontSize: 15, fontWeight: 800, marginBottom: 4 }}>{app.company}</p>
                    <p style={{ fontSize: 13, color: "#aaa" }}>{app.role_title}</p>
                    {app.job_url && (
                      <a href={app.job_url} target="_blank" rel="noreferrer" style={{ ...mono, fontSize: 11, color: "#666" }}>
                        Posting &nearr;
                      </a>
                    )}
                  </td>
                  <td style={{ padding: "18px 20px", fontWeight: 800, color: "#fff" }}>
                    {app.fit_analysis ? `${Math.round(app.fit_analysis.fit_score * 100)}%` : "—"}
                  </td>
                  <td style={{ padding: "18px 20px", ...mono, color: "#ccc", maxWidth: 200 }}>
                    {app.research_brief?.salary_estimate ?? "—"}
                  </td>
                  <td style={{ padding: "18px 20px", fontSize: 13, color: "#aaa", maxWidth: 200 }}>
                    {app.research_brief?.interview_difficulty ?? "—"}
                  </td>
                  <td style={{ padding: "18px 20px" }}>
                    <select
                      value={app.status}
                      disabled={busyId === app.id}
                      onChange={(e) => handleStatusChange(app, e.target.value as ApplicationStatus)}
                      style={{
                        background: "#111",
                        color: "#fff",
                        border: `1px solid ${STATUS_COLORS[app.status]}`,
                        padding: "8px 12px",
                        fontSize: 12,
                        fontWeight: 700,
                        textTransform: "uppercase" as const,
                        cursor: "pointer",
                      }}
                    >
                      {STATUS_OPTIONS.map((opt) => (
                        <option key={opt} value={opt}>
                          {opt}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td style={{ padding: "18px 20px", ...mono, color: app.sheets_synced ? "#22c55e" : "#666" }}>
                    {app.sheets_synced ? "Synced" : "Local"}
                  </td>
                  <td style={{ padding: "18px 20px", ...mono, color: "#888" }}>
                    {app.applied_at ? app.applied_at.slice(0, 10) : "—"}
                  </td>
                  <td style={{ padding: "18px 20px" }}>
                    <div style={{ display: "flex", gap: 10 }}>
                      <Link
                        to={`/results/${app.resume_sha256}?tab=phase4&appId=${app.id}`}
                        style={{
                          fontSize: 11,
                          fontWeight: 700,
                          letterSpacing: "0.08em",
                          textTransform: "uppercase" as const,
                          color: "#fff",
                          textDecoration: "none",
                          border: "1px solid #333",
                          padding: "6px 12px",
                        }}
                      >
                        Brief
                      </Link>
                      <button
                        onClick={() => handleDelete(app.id)}
                        disabled={busyId === app.id}
                        style={{
                          fontSize: 11,
                          fontWeight: 700,
                          letterSpacing: "0.08em",
                          textTransform: "uppercase" as const,
                          color: "#ef4444",
                          background: "transparent",
                          border: "1px solid #3a1a1a",
                          padding: "6px 12px",
                          cursor: "pointer",
                        }}
                      >
                        Delete
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
