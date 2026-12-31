import type { CSSProperties, ReactNode } from "react"
import type { AgentFinding, AgentReport, FindingVerdict } from "@/lib/agent-report"

const VERDICTS: Record<FindingVerdict, { label: string; pill: string; edge: string }> = {
  confirmed: { label: "Confirmed", pill: "audit-pill good", edge: "var(--good)" },
  refuted: { label: "Refuted", pill: "audit-pill bad", edge: "var(--bad)" },
  suspect: { label: "Suspect", pill: "audit-pill warn", edge: "var(--warn)" },
  unchecked: { label: "Unchecked", pill: "audit-pill", edge: "var(--line-strong)" },
}

const text: CSSProperties = {
  margin: 0, fontSize: "var(--text-body)", color: "var(--text-strong)", lineHeight: 1.55,
  whiteSpace: "pre-wrap", overflowWrap: "anywhere",
}
const small: CSSProperties = { ...text, fontSize: "var(--text-caption)", color: "var(--text-soft)" }
/** Bold, code and list dashes, as the tools write them. Everything else stays plain text, so nothing in a report runs. */
function rich(source: string): ReactNode[] {
  return source.replace(/^( *)[-*] /gm, "$1\u2022 ").split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/).map((part, i) =>
    i % 2 === 0 ? part : part[0] === "`"
      ? <code key={i}>{part.slice(1, -1)}</code>
      : <strong key={i}>{rich(part.slice(2, -2))}</strong>)
}
const heading: CSSProperties = { ...text, fontWeight: 600, color: "var(--foreground)" }
const row: CSSProperties = { display: "flex", flexWrap: "wrap", alignItems: "flex-start", justifyContent: "space-between", gap: "4px 12px" }

function Finding({ finding }: { finding: AgentFinding }) {
  const verdict = finding.verdict && VERDICTS[finding.verdict]
  return (
    <li style={{
      display: "flex", flexDirection: "column", gap: 8, minWidth: 0, padding: "10px 12px",
      background: "var(--surface-1)", border: "1px solid var(--line)", borderRadius: "var(--corner-m)",
      borderLeft: `3px solid ${verdict ? verdict.edge : "var(--line-strong)"}`,
    }}>
      <div style={row}>
        <h5 style={{ ...heading, flex: "1 1 100%" }}>{rich(finding.title)}</h5>
        {verdict && <span className={verdict.pill}>{verdict.label}</span>}
      </div>
      {finding.body && <p style={text}>{rich(finding.body)}</p>}
      {finding.reason && <p style={{ ...small, paddingTop: 8, borderTop: "1px solid var(--line)" }}>Rival: {rich(finding.reason)}</p>}
    </li>
  )
}

/** An agent's report with the rival's verdict on each finding. Refuted findings stay readable. */
export function AgentReportView({ report }: { report: AgentReport }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      {report.summary && <p style={text}>{rich(report.summary)}</p>}
      <div style={row}>
        <h4 style={heading}>Findings</h4>
        {report.checkedBy && <span style={small}>{`Checked by ${report.checkedBy}`}</span>}
      </div>
      {report.checkNote && <p role="status" style={small}>{report.checkNote}</p>}
      {report.findings.length === 0 ? <p style={text}>No findings.</p> : (
        <ol style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 8 }}>
          {report.findings.map((finding, i) => <Finding key={i} finding={finding} />)}
        </ol>
      )}
      {report.notes.length > 0 && (
        <ul aria-label="Report notes" style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 4 }}>
          {report.notes.map((note, i) => (
            <li key={i} style={note.startsWith("Warning:") ? { ...small, color: "var(--warn)" } : small}>{rich(note)}</li>
          ))}
        </ul>
      )}
    </div>
  )
}
