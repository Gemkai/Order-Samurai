import { isReportLocked, type ReportEntry } from "@/lib/reports"

const ACCENT: Record<string, string> = { audit: "var(--sword)", claude: "var(--brush)", antigravity: "var(--bow)", codex: "var(--arts)" }
const accentOf = (r: ReportEntry) => ACCENT[r.kind === "audit" ? "audit" : r.platform ?? ""] ?? "var(--arts)"
const dateOf = (r: ReportEntry) => r.kind === "weekly" && r.week ? r.week : r.generated.slice(0, 10)

// A locked report's content never reaches the page; this stands in under the blur.
const LOCKED_PLACEHOLDER = "<h1>Past report</h1><p>" + "Report history is part of Order Samurai Pro. ".repeat(6) + "</p>"

export interface ReportsLogProps {
  entries: ReportEntry[]
  activeIdx: number
  html: string
  isPro: boolean
  onSelect: (idx: number) => void
}

/** The Reports tab's log: real reports from public/reports/index.json. */
export function ReportsLog({ entries, activeIdx, html, isPro, onSelect }: ReportsLogProps) {
  if (entries.length === 0) {
    return (
      <div className="glass" style={{ borderRadius: "var(--corner-l)", padding: 36, textAlign: "center", border: "1px dashed var(--line)", background: "var(--surface-1)" }}>
        <h3 className="mono" style={{ margin: "0 0 10px", fontSize: "0.95rem", color: "var(--foreground)", letterSpacing: 1 }}>No reports yet</h3>
        <p className="mono" style={{ margin: "0 auto", fontSize: "var(--text-label)", color: "var(--muted-foreground)", lineHeight: 1.6, maxWidth: 520 }}>
          Run <code>samurai audit</code> for a full audit of this machine. Its report appears here, and weekly
          reports join it as local telemetry accumulates.
        </p>
      </div>
    )
  }

  const current = entries[activeIdx] ?? entries[0]
  const locked = isReportLocked(entries.indexOf(current), isPro)

  return (
    <div style={{ display: "flex", gap: 20, alignItems: "flex-start", flexWrap: "wrap" }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 6, minWidth: 220 }}>
        {entries.map((r, idx) => {
          const on = current === r
          return (
            <button key={r.file} onClick={() => onSelect(idx)} className="mono"
              style={{ display: "flex", alignItems: "center", gap: 8, padding: "8px 12px", borderRadius: "var(--corner-m)", cursor: "pointer", textAlign: "left", width: "100%",
                background: on ? "var(--surface-2)" : "var(--surface-1)",
                border: `1px solid ${on ? "var(--line)" : "var(--surface-1)"}`,
                borderLeft: `3px solid ${on ? accentOf(r) : "transparent"}`,
                color: on ? accentOf(r) : "var(--text-soft)", fontSize: "var(--text-caption)" }}>
              <span style={{ display: "flex", flexDirection: "column", gap: 2 }}>
                <span>{r.title}</span>
                <span style={{ fontSize: "var(--text-caption)", opacity: 0.7 }}>{dateOf(r)}</span>
              </span>
              {isReportLocked(idx, isPro) && <span style={{ marginLeft: "auto", fontSize: "var(--text-caption)" }}>🔒</span>}
            </button>
          )
        })}
      </div>

      <div style={{ flex: 1, minWidth: "min(100%, 360px)", position: "relative", borderRadius: "var(--corner-l)", overflow: "hidden" }}>
        <div className="glass report-md" style={{
          borderRadius: "var(--corner-l)", padding: "24px 30px",
          borderLeft: `3px solid ${accentOf(current)}`,
          ...(locked ? { filter: "blur(6px)", opacity: 0.4, pointerEvents: "none", userSelect: "none" } : {}),
        }} dangerouslySetInnerHTML={{ __html: locked ? LOCKED_PLACEHOLDER : html }} />

        {locked && (
          <div style={{ position: "absolute", inset: 0, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "flex-start", paddingTop: 96, gap: 10, background: "rgba(5,5,5,0.55)", backdropFilter: "blur(4px)" }}>
            <div style={{ fontSize: 24 }}>🔒</div>
            <div className="mono" style={{ fontSize: "var(--text-caption)", letterSpacing: 2, color: "var(--warn)", fontWeight: 700 }}>PAST REPORTS · PRO</div>
            <div className="mono" style={{ fontSize: "var(--text-caption)", color: "var(--text-soft)" }}>Your latest report is included in Free. Report history ships with Pro.</div>
          </div>
        )}
      </div>
    </div>
  )
}
