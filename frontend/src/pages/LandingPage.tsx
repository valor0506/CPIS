import { Link } from "react-router-dom";

const S = {
  page: { minHeight: "100vh", background: "#0B0B0B" } as React.CSSProperties,
  hero: {
    display: "grid",
    gridTemplateColumns: "1fr 1fr",
    minHeight: "calc(100vh - 62px)",
    borderBottom: "1px solid #1a1a1a",
  } as React.CSSProperties,
  heroLeft: {
    padding: "80px 48px",
    display: "flex",
    flexDirection: "column",
    justifyContent: "flex-end",
    borderRight: "1px solid #1a1a1a",
  } as React.CSSProperties,
  heroRight: {
    background: "#2200FF",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
  } as React.CSSProperties,
  kicker: {
    fontSize: 11,
    fontWeight: 600,
    letterSpacing: "0.15em",
    textTransform: "uppercase" as const,
    color: "#888",
    marginBottom: 32,
  },
  h1: {
    fontSize: "clamp(3.5rem, 6vw, 6.5rem)",
    fontWeight: 900,
    lineHeight: 1.0,
    letterSpacing: "-0.02em",
    marginBottom: 32,
  },
  heroBody: { fontSize: 16, color: "#888", lineHeight: 1.6, maxWidth: 440, marginBottom: 48 },
  blueTag: {
    fontSize: "clamp(3rem, 7vw, 8rem)",
    fontWeight: 900,
    color: "#fff",
    letterSpacing: "-0.02em",
  },
  howSection: { padding: "100px 48px", borderBottom: "1px solid #1a1a1a" },
  howGrid: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: 80, marginTop: 64 },
  howStep: { borderTop: "1px solid #1a1a1a", padding: "28px 0" },
  stepNum: { fontSize: 11, fontWeight: 600, color: "#888", letterSpacing: "0.1em", marginBottom: 12 },
  stepTitle: { fontSize: 20, fontWeight: 800, marginBottom: 10, letterSpacing: "-0.01em" },
  stepDesc: { fontSize: 14, color: "#888", lineHeight: 1.6 },
  ctaSection: {
    display: "grid",
    gridTemplateColumns: "1fr 1fr",
    borderBottom: "1px solid #1a1a1a",
  } as React.CSSProperties,
  ctaLeft: { padding: "100px 48px", borderRight: "1px solid #1a1a1a" },
  ctaRight: { padding: "100px 48px", display: "flex", flexDirection: "column" as const, justifyContent: "flex-end" },
  footer: {
    padding: "32px 48px",
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    borderTop: "1px solid #1a1a1a",
  } as React.CSSProperties,
  footerText: { fontSize: 12, color: "#555" },
};

const btnPrimary: React.CSSProperties = {
  display: "inline-flex", alignItems: "center", gap: 8,
  background: "#fff", color: "#0B0B0B",
  fontSize: 12, fontWeight: 700,
  letterSpacing: "0.1em", textTransform: "uppercase",
  padding: "14px 28px", textDecoration: "none", border: "none", cursor: "pointer",
};

const btnOutline: React.CSSProperties = {
  display: "inline-flex", alignItems: "center", gap: 8,
  background: "transparent", color: "#fff",
  fontSize: 12, fontWeight: 700,
  letterSpacing: "0.1em", textTransform: "uppercase",
  padding: "13px 28px", textDecoration: "none", border: "1px solid #333",
};

export function LandingPage() {
  return (
    <div style={S.page}>
      {/* ---- HERO ---- */}
      <section style={S.hero}>
        <div style={S.heroLeft}>
          <p style={S.kicker}>Personal Job-Application Copilot</p>
          <h1 style={S.h1}>
            Upload.<br />
            Research.<br />
            Apply.
          </h1>
          <p style={S.heroBody}>
            Upload your PDF resume once. CPIS indexes it in ChromaDB, checks your fit against any target role, searches the web for salary, interview difficulty, and prep questions, and tracks Researching vs. Applied roles in SQLite and Google Sheets.
          </p>
          <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
            <Link to="/upload" style={btnPrimary}
              onMouseEnter={e => { e.currentTarget.style.background = "#2200FF"; e.currentTarget.style.color = "#fff"; }}
              onMouseLeave={e => { e.currentTarget.style.background = "#fff"; e.currentTarget.style.color = "#0B0B0B"; }}>
              Upload Resume &rarr;
            </Link>
            <Link to="/applications" style={btnOutline}
              onMouseEnter={e => { e.currentTarget.style.borderColor = "#fff"; }}
              onMouseLeave={e => { e.currentTarget.style.borderColor = "#333"; }}>
              Open Tracker
            </Link>
          </div>
        </div>
        <div style={S.heroRight}>
          <span style={S.blueTag}>CPIS</span>
        </div>
      </section>

      {/* ---- HOW IT WORKS ---- */}
      <section style={S.howSection} id="how">
        <p style={{ ...S.kicker }}>How we process</p>
        <div style={S.howGrid}>
          <div>
            <h2 style={{ fontSize: "clamp(2.5rem,4vw,4.5rem)", fontWeight: 900, lineHeight: 1.05, letterSpacing: "-0.02em" }}>
              Four stages.<br />One career copilot.
            </h2>
          </div>
          <div>
            <div style={S.howStep}>
              <p style={S.stepNum}>01 — Ingestion</p>
              <p style={S.stepTitle}>Deterministic Validation &amp; Parsing</p>
              <p style={S.stepDesc}>PDF magic-byte verification, SHA-256 deduplication, and regex text sanitization via StandardDocumentParser.</p>
            </div>
            <div style={S.howStep}>
              <p style={S.stepNum}>02 — RAG Index</p>
              <p style={S.stepTitle}>ChromaDB Vector Storage</p>
              <p style={S.stepDesc}>500-character overlapping chunks embedded with local all-MiniLM-L6-v2 and persisted in ChromaDB for fast semantic lookup.</p>
            </div>
            <div style={S.howStep}>
              <p style={S.stepNum}>03 — Extraction</p>
              <p style={S.stepTitle}>Self-Correcting LangGraph Parser</p>
              <p style={S.stepDesc}>Classifies the PDF and extracts a validated ResumeSchema with up to 3 bounded self-correction cycles.</p>
            </div>
            <div style={S.howStep}>
              <p style={S.stepNum}>04 — Role Research &amp; Tracker</p>
              <p style={S.stepTitle}>Web-Grounded Prep + Sheets Sync</p>
              <p style={S.stepDesc}>Scores role fit &amp; skill gaps, searches the web for salary and interview difficulty, coaches you via RAG Q&amp;A, and logs Researching vs. Applied roles to SQLite &amp; Google Sheets.</p>
            </div>
          </div>
        </div>
      </section>

      {/* ---- CTA ---- */}
      <section style={S.ctaSection}>
        <div style={S.ctaLeft}>
          <p style={S.kicker}>Ready to run</p>
          <h2 style={{ fontSize: "clamp(2.5rem,4vw,4.5rem)", fontWeight: 900, lineHeight: 1.05, letterSpacing: "-0.02em", marginTop: 24, marginBottom: 48 }}>
            Research your next role<br />before you hit apply.
          </h2>
          <Link to="/upload" style={btnPrimary}
            onMouseEnter={e => { e.currentTarget.style.background = "#2200FF"; e.currentTarget.style.color = "#fff"; }}
            onMouseLeave={e => { e.currentTarget.style.background = "#fff"; e.currentTarget.style.color = "#0B0B0B"; }}>
            Start Now &rarr;
          </Link>
        </div>
        <div style={S.ctaRight}>
          <div style={{ borderTop: "1px solid #1a1a1a", paddingTop: 28, marginBottom: 28 }}>
            <p style={{ fontSize: 11, color: "#555", letterSpacing: "0.1em", textTransform: "uppercase", marginBottom: 8 }}>Stack</p>
            <p style={{ fontSize: 16, fontWeight: 700 }}>FastAPI + LangGraph + ChromaDB + SQLite</p>
          </div>
          <div style={{ borderTop: "1px solid #1a1a1a", paddingTop: 28, marginBottom: 28 }}>
            <p style={{ fontSize: 11, color: "#555", letterSpacing: "0.1em", textTransform: "uppercase", marginBottom: 8 }}>Automated Suite</p>
            <p style={{ fontSize: 16, fontWeight: 700 }}>44 / 44 Tests Passing</p>
          </div>
          <div style={{ borderTop: "1px solid #1a1a1a", paddingTop: 28 }}>
            <p style={{ fontSize: 11, color: "#555", letterSpacing: "0.1em", textTransform: "uppercase", marginBottom: 8 }}>Web Grounding &amp; Sync</p>
            <p style={{ fontSize: 16, fontWeight: 700 }}>Google Search + Google Sheets</p>
          </div>
        </div>
      </section>

      {/* ---- FOOTER ---- */}
      <footer style={S.footer}>
        <span style={S.footerText}>CPIS &mdash; Career Pipeline Intelligence System</span>
        <span style={S.footerText}>Personal Career Copilot</span>
        <a href="https://github.com/valor0506/CPIS" target="_blank" rel="noreferrer" style={{ ...S.footerText, color: "#555", textDecoration: "none" }}>GitHub &rarr;</a>
      </footer>
    </div>
  );
}
