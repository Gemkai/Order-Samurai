import { useEffect, useState } from "react"
import { motion, AnimatePresence } from "motion/react"
import { X, Terminal, Info, Zap, ChevronRight } from "lucide-react"
import { PILLARS, type PillarKey, type WIDPayload, type Reflex, type VersionStatus } from "@/types"
import logoImg from "@/assets/logo.png"
import {
  loadPayload, liveSimCounts, METRIC_DOCS, metricLabel, type FlatMetric,
} from "@/lib/data"
import {
  num, platformMetricVal, reflexMetric, resolveHero, scoreMap,
  isProEntitled, isPillarUnlocked, isReflexUnlocked, visibleAttention,
} from "@/lib/metrics"
import {
  ScoreNumber, ScoreDelta, PillarStatus, TrendMark, Sparkline,
} from "@/components/helpers"
import { tierColor } from "@/components/helper-values"
import { ReflexPanel, type ReflexProps } from "@/components/ReflexList"
import { RemediationPanel } from "@/components/RemediationPanel"
import { PillarPage } from "@/components/PillarPage"
import { useDojo, type DojoProps } from "@/hooks/useDojo"
import { UpdateBanner } from "@/components/UpdateBanner"
import { fetchVersionStatus, resolveVersionStatus } from "@/lib/version"
import { IconTorii, IconShuriken, IconKatana, IconFan, IconArmor, IconYinYang } from "@/components/SamuraiIcons"
import { LandingPage } from "@/components/LandingPage"
import { ReportsLog } from "@/components/ReportsLog"
import { isReportLocked, loadReportHtml, loadReportIndex, type ReportEntry } from "@/lib/reports"

type GlyphKey = "overview" | "bow" | "sword" | "brush" | "arts" | "reports"
function NavIcon({ k, size, color }: { k: GlyphKey; size: number; color?: string }) {
  const props = { size, style: { flexShrink: 0, color } }
  if (k === "overview") return <IconTorii {...props} />
  if (k === "bow")      return <IconShuriken {...props} />
  if (k === "sword")    return <IconKatana {...props} />
  if (k === "brush")    return <IconFan {...props} />
  if (k === "arts")     return <IconArmor {...props} />
  if (k === "reports")  return <IconYinYang {...props} />
  return null
}

/** Security first: it is the pillar every tier has. */
const ORDERED_PILLARS = [...PILLARS].sort((a, b) => Number(b.key === "sword") - Number(a.key === "sword"))

type View = "overview" | PillarKey | "reports"

interface RubricRow {
  name: string
  weight: number
  warn: number
  fail: number
  dir: "lower" | "higher"
  per?: string | null
  desc: string
}

/** Collect graded metrics (those carrying an effective rule) per pillar, heaviest first. */
function rubricFromPayload(pillars: WIDPayload["pillars"]): Record<PillarKey, RubricRow[]> {
  const out: Record<PillarKey, RubricRow[]> = { bow: [], sword: [], brush: [], arts: [] }
  for (const pk of Object.keys(out) as PillarKey[]) {
    for (const groups of Object.values(pillars[pk] ?? {})) {
      for (const [mk, env] of Object.entries(groups)) {
        if (!env.rule) continue
        out[pk].push({
          name: metricLabel(mk),
          weight: env.rule.weight, warn: env.rule.warn, fail: env.rule.fail,
          dir: env.rule.dir, per: env.rule.per,
          desc: METRIC_DOCS[mk]?.what ?? "",
        })
      }
    }
    out[pk].sort((a, b) => b.weight - a.weight || a.name.localeCompare(b.name))
  }
  return out
}

/** Header strip: harnesses `samurai audit` reads session logs for (agentica_core/full_audit.py: Claude Code and Codex). Keys are agentica_core/platforms.json record_counts keys. */
export const HARNESS_CONFIG: { key: string; label: string; unit: string; color: string }[] = [
  { key: "claude", label: "Claude Code", unit: "sessions", color: "var(--brush)" },
  { key: "codex", label: "Codex CLI", unit: "tasks", color: "var(--arts)" },
]

/** Hosted-demo only (?demo): sample reports for the marketing site. Installs read real ones. */
const DEMO_REPORTS = [
  {
    file: "w43.md",
    week: "2026-W52 (Current Week)",
    isCurrent: true,
    platform: "claude-code",
    title: "Samurai Audit — 2026-W52 (sample)",
    html: `<div style="font-family:var(--font-mono);font-size:12px;color:rgba(255,255,255,0.6);">SAMURAI AUDIT · 2026-W52 · WEEK OF DEC 21 · <span style="color:#facc15;">SAMPLE DATA, SYNTHETIC VALUES</span></div>
      <h2 style="margin:8px 0 16px;font-size:1.4rem;color:#4ade80;">Order Samurai -- first blood report</h2>
      <pre style="font-family:var(--font-mono);font-size:12px;line-height:1.7;color:rgba(255,255,255,0.85);white-space:pre-wrap;">  sessions scanned:         41 (sample)
  kill-chain findings:      SIMULATED — not wired in the first-blood cutline
  Claude Code (sample):
    sessions scanned: 29
    tool calls: 1312
    tokens input: 2104331
    tokens cached: 18840290
    tokens output: 396118
    token usage recorded in 29 of 29 sessions
  Codex (sample):
    sessions scanned: 12
    tool calls: 487
    tokens input: 903442
    tokens cached: 5120077
    tokens output: 141260
    token usage recorded in 12 of 12 sessions
    Estimated cost: unavailable for Codex (logs record tokens, not prices)
  total cost (est.):        $41.30  (Claude Code sessions only)
  spend spikes (>= $5.0):
    - sample-project / 3f9a21c0: $6.84
  note: Claude Code total_cost is ESTIMATED from public per-token list pricing, not your actual invoice.</pre>
      <p style="font-size:0.8rem;color:rgba(255,255,255,0.55);line-height:1.6;">Illustrative format only: every figure above is a synthetic sample, none was measured. Your own report is written by <code>samurai audit</code> and depends on your setup and logs. Codex sessions show token totals but never a dollar figure, and are excluded from the totals above.</p>
    `
  },
  {
    file: "w42.md",
    week: "2026-W51 (Past Week)",
    isCurrent: false,
    platform: "claude-code",
    title: "Samurai Audit — 2026-W51 (sample)",
    html: `<div style="font-family:var(--font-mono);font-size:12px;color:rgba(255,255,255,0.6);">SAMURAI AUDIT · 2026-W51 · WEEK OF DEC 14 · <span style="color:#facc15;">SAMPLE DATA, SYNTHETIC VALUES</span></div>
      <p style="font-size:0.85rem;color:rgba(255,255,255,0.7);">Earlier sample report in the same format. Past weeks ship with Pro.</p>
    `
  },
  {
    file: "w41.md",
    week: "2026-W50 (Past Week)",
    isCurrent: false,
    platform: "codex-cli",
    title: "Samurai Audit — 2026-W50 (sample)",
    html: `<div style="font-family:var(--font-mono);font-size:12px;color:rgba(255,255,255,0.6);">SAMURAI AUDIT · 2026-W50 · WEEK OF DEC 7 · <span style="color:#facc15;">SAMPLE DATA, SYNTHETIC VALUES</span></div>
      <p style="font-size:0.85rem;color:rgba(255,255,255,0.7);">Earlier sample report in the same format. Past weeks ship with Pro.</p>
    `
  }
]

/** Real reports: public/reports/index.json, written by `samurai audit` and weekly_report.py. */
function LiveReports({ isPro }: { isPro: boolean }) {
  const [entries, setEntries] = useState<ReportEntry[] | null>(null)
  const [activeIdx, setActiveIdx] = useState(0)
  const [html, setHtml] = useState("")

  useEffect(() => { loadReportIndex().then(setEntries) }, [])

  // A locked (Free, older) report is never fetched.
  const file = isReportLocked(activeIdx, isPro) ? undefined : entries?.[activeIdx]?.file
  useEffect(() => {
    if (!file) return
    let live = true
    loadReportHtml(file)
      .then((h) => { if (live) setHtml(h) })
      .catch(() => { if (live) setHtml("<p>This report could not be loaded.</p>") })
    return () => { live = false }
  }, [file])

  if (entries === null) return <div className="mono" style={{ fontSize: "0.75rem", color: "var(--muted-foreground)" }}>Loading reports…</div>
  return <ReportsLog entries={entries} activeIdx={activeIdx} html={file ? html : ""} isPro={isPro} onSelect={setActiveIdx} />
}

function Reports({ payload }: { payload: WIDPayload }) {
  const [subTab, setSubTab] = useState<"logs" | "rubric">("logs")
  const [activeIdx, setActiveIdx] = useState(0)
  const isPro = isProEntitled(payload)

  const ACCENT: Record<string, string> = { "claude-code": "var(--brush)", antigravity: "var(--bow)", "codex-cli": "var(--arts)" }
  const rubricData = rubricFromPayload(payload.pillars)

  const fmtT = (r: RubricRow, v: number) => {
    const n = v >= 10000 ? `${Math.round(v / 1000)}k` : `${+v.toFixed(2)}`
    return r.per === "session" ? `${n}/sess` : n
  }

  const weightColor = (w: number) => {
    if (w >= 3.0) return "var(--sword)"
    if (w >= 2.0) return "var(--bow)"
    return "var(--muted-foreground)"
  }

  const currentRep = DEMO_REPORTS[activeIdx] ?? DEMO_REPORTS[0]

  return (
    <section className="page-enter">
      <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 20,
        paddingBottom: 16, borderBottom: "1px solid rgba(255,255,255,0.055)" }}>
        <span style={{ fontSize: "1.6rem" }}>📜</span>
        <h2 style={{ fontSize: "1.4rem", margin: 0, letterSpacing: 2, textTransform: "uppercase" }}>Reports</h2>
        <div style={{ marginLeft: "auto", display: "flex", gap: 6 }}>
          <button onClick={() => setSubTab("logs")} className="mono"
            style={{ padding: "6px 12px", borderRadius: 8, cursor: "pointer", fontSize: "var(--text-caption)", letterSpacing: 1, textTransform: "uppercase",
              background: subTab === "logs" ? "rgba(255,255,255,0.05)" : "transparent",
              border: `1px solid ${subTab === "logs" ? "var(--arts)" : "rgba(255,255,255,0.06)"}`,
              color: subTab === "logs" ? "var(--arts)" : "rgba(255,255,255,0.45)", transition: "0.2s" }}>
            Weekly Logs
          </button>
          <button onClick={() => setSubTab("rubric")} className="mono"
            style={{ padding: "6px 12px", borderRadius: 8, cursor: "pointer", fontSize: "var(--text-caption)", letterSpacing: 1, textTransform: "uppercase",
              background: subTab === "rubric" ? "rgba(255,255,255,0.05)" : "transparent",
              border: `1px solid ${subTab === "rubric" ? "var(--arts)" : "rgba(255,255,255,0.06)"}`,
              color: subTab === "rubric" ? "var(--arts)" : "rgba(255,255,255,0.45)", transition: "0.2s" }}>
            Scoring Rubric
          </button>
        </div>
      </div>

      {subTab === "logs" ? (
        (() => {
          const isDemo = typeof window !== "undefined" && (window.location.search.includes("demo") || window.location.hash.includes("demo") || window.location.pathname.includes("demo"))
          if (!isDemo) return <LiveReports isPro={isPro} />
          return (
            <div style={{ display: "flex", gap: 20, alignItems: "flex-start", flexWrap: "wrap" }}>
              <div style={{ display: "flex", flexDirection: "column", gap: 6, minWidth: 220 }}>
                {DEMO_REPORTS.map((r, idx) => {
                  const on = activeIdx === idx
                  return (
                    <button key={r.file} onClick={() => setActiveIdx(idx)} className="mono"
                      style={{ display: "flex", alignItems: "center", gap: 8, padding: "8px 12px", borderRadius: 8, cursor: "pointer", textAlign: "left", width: "100%",
                        background: on ? "rgba(255,255,255,0.05)" : "rgba(255,255,255,0.01)",
                        border: `1px solid ${on ? "rgba(255,255,255,0.12)" : "rgba(255,255,255,0.04)"}`,
                        borderLeft: `3px solid ${on ? (ACCENT[r.platform] ?? "var(--arts)") : "transparent"}`,
                        color: on ? (ACCENT[r.platform] ?? "var(--arts)") : "rgba(255,255,255,0.6)", fontSize: "var(--text-caption)" }}>
                      <span>{r.week}</span>
                      {!r.isCurrent && !isPro && <span style={{ marginLeft: "auto", fontSize: 12 }}>🔒</span>}
                    </button>
                  )
                })}
              </div>

              <div style={{ flex: 1, minWidth: 360, position: "relative", borderRadius: 18, overflow: "hidden" }}>
                <div className="glass report-md" style={{
                  borderRadius: 18, padding: "24px 30px",
                  borderLeft: `3px solid ${ACCENT[currentRep.platform] ?? "var(--arts)"}`,
                  ...((currentRep.isCurrent || isPro) ? {} : { filter: "blur(6px)", opacity: 0.4, pointerEvents: "none", userSelect: "none" })
                }} dangerouslySetInnerHTML={{ __html: currentRep.html }} />

                {!currentRep.isCurrent && !isPro && (
                  <div style={{ position: "absolute", inset: 0, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 10, background: "rgba(5,5,5,0.55)", backdropFilter: "blur(4px)" }}>
                    <div style={{ fontSize: 24 }}>🔒</div>
                    <div className="mono" style={{ fontSize: 12, letterSpacing: 2, color: "#facc15", fontWeight: 700 }}>PAST WEEKLY AUDIT REPORTS · PRO</div>
                    <div className="mono" style={{ fontSize: 12, color: "rgba(255,255,255,0.6)" }}>Current week report is included in Free. Historical archives ship with Pro.</div>
                  </div>
                )}
              </div>
            </div>
          )
        })()
      ) : (
        <div className="page-enter" style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          {/* Header Explanation — mirrors insights._health() + insights.annotate() */}
          <div className="glass" style={{ borderRadius: 18, padding: 24, borderLeft: "3px solid var(--arts)", background: "rgba(255,255,255,0.01)" }}>
            <h3 className="mono" style={{ margin: "0 0 10px", fontSize: "0.85rem", letterSpacing: 1.5, textTransform: "uppercase", color: "var(--foreground)" }}>How Scoring Works — Thresholds → Health → Pillar Status</h3>
            <p className="mono" style={{ margin: 0, fontSize: "0.75rem", lineHeight: 1.7, color: "var(--muted-foreground)" }}>
              <strong style={{ color: "var(--foreground)" }}>1 · Tiers.</strong>{" "}
              Each graded metric has a <strong style={{ color: "var(--foreground)" }}>warn</strong> and <strong style={{ color: "var(--foreground)" }}>fail</strong> threshold.
              Crossing warn raises a <span style={{ color: "var(--bow)" }}>HIGH</span> reflex; crossing fail escalates to <span style={{ color: "var(--sword)" }}>CRITICAL</span> and queues the metric's remediation skill.
              <br />
              <strong style={{ color: "var(--foreground)" }}>2 · Health curve.</strong>{" "}
              The same thresholds map each value onto a continuous 0–100 health: <span style={{ color: "var(--brush)" }}>100</span> at or inside warn,
              sliding down to <span style={{ color: "var(--brush)" }}>40</span> at the fail threshold, then decaying toward <span style={{ color: "var(--brush)" }}>0</span> the further it runs past fail.
              Per-session metrics are normalized by session count first.
              <br />
              <strong style={{ color: "var(--foreground)" }}>3 · Pillar status.</strong>{" "}
              A pillar's <strong style={{ color: "var(--foreground)" }}>status</strong> is its worst metric tier — one CRITICAL metric marks the whole pillar CRITICAL, shown as a chip with the passing fraction (e.g. 9/11).
              No averaging can hide a hard failure. There is no blended pillar score: the weighted-mean drift index was retired 2026-07-19 —
              slow broad degradation is caught per-metric by trajectory early-warnings and σ-anomaly reflexes instead.
              Any metric below 60 health is flagged on the pillar card. Simulated and informational metrics never contribute.
              Weights are priority hints (sort order in Needs Attention), never multipliers.
              <br />
              <strong style={{ color: "var(--foreground)" }}>4 · Calibration.</strong>{" "}
              Thresholds below are the <em>effective</em> values: data-derived calibration (thresholds.json, recalibrated from trailing history) overrides the hand-set defaults where available.
            </p>
            <div style={{ marginTop: 14, display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
              <div style={{ padding: "8px 12px", background: "rgba(0,0,0,0.3)", borderRadius: 8, border: "1px solid rgba(255,255,255,0.05)" }}>
                <code className="mono" style={{ fontSize: "0.75rem", color: "var(--brush)" }}>
                  Pillar Status = worst(metric tiers) · passing/graded
                </code>
              </div>
              {[
                { label: "PASS", color: "rgba(255,255,255,0.25)", bg: "rgba(255,255,255,0.04)", desc: "health 100" },
                { label: "HIGH", color: "var(--bow)", bg: "rgba(250,204,21,0.08)", desc: "health 99–40" },
                { label: "CRITICAL", color: "var(--sword)", bg: "rgba(239,68,68,0.08)", desc: "health ≤ 40 → reflex fires" },
              ].map((t) => (
                <div key={t.label} style={{ padding: "5px 10px", borderRadius: 6, background: t.bg, border: `1px solid ${t.color}33`, display: "flex", alignItems: "center", gap: 7 }}>
                  <span className="mono" style={{ fontSize: "var(--text-caption)", color: t.color, fontWeight: 700, letterSpacing: 1 }}>{t.label}</span>
                  <span className="mono" style={{ fontSize: "var(--text-caption)", color: "var(--muted-foreground)" }}>{t.desc}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Pillars Grid */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(340px, 1fr))", gap: 20 }}>
            {/* Bow */}
            <div className="glass-bow-card" style={{ padding: 20, borderRadius: 20, display: "flex", flexDirection: "column", gap: 14, background: "rgba(90, 70, 5, 0.04)", border: "1px solid rgba(250, 204, 21, 0.15)" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10, borderBottom: "1px solid rgba(250,204,21,0.15)", paddingBottom: 10 }}>
                <IconShuriken size={20} style={{ color: "var(--bow)" }} />
                <h4 className="mono" style={{ fontSize: "0.75rem", margin: 0, letterSpacing: 1, color: "var(--bow)" }}>Way of the Bow (Operations)</h4>
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {rubricData.bow.map((m) => (
                  <div key={m.name} style={{ display: "flex", flexDirection: "column", gap: 3, borderBottom: "1px solid rgba(255,255,255,0.03)", paddingBottom: 6 }}>
                    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                      <span className="mono" style={{ fontSize: "0.75rem", fontWeight: 600 }}>{m.name}</span>
                      <span className="mono" style={{ fontSize: "var(--text-caption)", color: weightColor(m.weight), background: "rgba(0,0,0,0.25)", padding: "1px 5px", borderRadius: 4, whiteSpace: "nowrap" }}>
                        {m.dir === "lower" ? "↓" : "↑"} warn:{fmtT(m, m.warn)} · fail:{fmtT(m, m.fail)} · w{m.weight.toFixed(0)}
                      </span>
                    </div>
                    <span style={{ fontSize: "var(--text-caption)", color: "var(--muted-foreground)", lineHeight: 1.4 }}>{m.desc}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Sword */}
            <div className="glass-sword-card" style={{ padding: 20, borderRadius: 20, display: "flex", flexDirection: "column", gap: 14, background: "rgba(80, 10, 10, 0.04)", border: "1px solid rgba(239, 68, 68, 0.15)" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10, borderBottom: "1px solid rgba(239,68,68,0.15)", paddingBottom: 10 }}>
                <IconKatana size={20} style={{ color: "var(--sword)" }} />
                <h4 className="mono" style={{ fontSize: "0.75rem", margin: 0, letterSpacing: 1, color: "var(--sword)" }}>Way of the Sword (Security)</h4>
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {rubricData.sword.map((m) => (
                  <div key={m.name} style={{ display: "flex", flexDirection: "column", gap: 3, borderBottom: "1px solid rgba(255,255,255,0.03)", paddingBottom: 6 }}>
                    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                      <span className="mono" style={{ fontSize: "0.75rem", fontWeight: 600 }}>{m.name}</span>
                      <span className="mono" style={{ fontSize: "var(--text-caption)", color: weightColor(m.weight), background: "rgba(0,0,0,0.25)", padding: "1px 5px", borderRadius: 4, whiteSpace: "nowrap" }}>
                        {m.dir === "lower" ? "↓" : "↑"} warn:{fmtT(m, m.warn)} · fail:{fmtT(m, m.fail)} · w{m.weight.toFixed(0)}
                      </span>
                    </div>
                    <span style={{ fontSize: "var(--text-caption)", color: "var(--muted-foreground)", lineHeight: 1.4 }}>{m.desc}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Brush */}
            <div className="glass-brush-card" style={{ padding: 20, borderRadius: 20, display: "flex", flexDirection: "column", gap: 14, background: "rgba(75, 10, 48, 0.04)", border: "1px solid rgba(244, 114, 182, 0.15)" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10, borderBottom: "1px solid rgba(244,114,182,0.15)", paddingBottom: 10 }}>
                <IconFan size={20} style={{ color: "var(--brush)" }} />
                <h4 className="mono" style={{ fontSize: "0.75rem", margin: 0, letterSpacing: 1, color: "var(--brush)" }}>Way of the Brush (Architecture)</h4>
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {rubricData.brush.map((m) => (
                  <div key={m.name} style={{ display: "flex", flexDirection: "column", gap: 3, borderBottom: "1px solid rgba(255,255,255,0.03)", paddingBottom: 6 }}>
                    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                      <span className="mono" style={{ fontSize: "0.75rem", fontWeight: 600 }}>{m.name}</span>
                      <span className="mono" style={{ fontSize: "var(--text-caption)", color: weightColor(m.weight), background: "rgba(0,0,0,0.25)", padding: "1px 5px", borderRadius: 4, whiteSpace: "nowrap" }}>
                        {m.dir === "lower" ? "↓" : "↑"} warn:{fmtT(m, m.warn)} · fail:{fmtT(m, m.fail)} · w{m.weight.toFixed(0)}
                      </span>
                    </div>
                    <span style={{ fontSize: "var(--text-caption)", color: "var(--muted-foreground)", lineHeight: 1.4 }}>{m.desc}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Arts */}
            <div className="glass-arts-card" style={{ padding: 20, borderRadius: 20, display: "flex", flexDirection: "column", gap: 14, background: "rgba(38, 38, 38, 0.06)", border: "1px solid rgba(255, 255, 255, 0.08)" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10, borderBottom: "1px solid rgba(255,255,255,0.1)", paddingBottom: 10 }}>
                <IconArmor size={20} style={{ color: "var(--arts)" }} />
                <h4 className="mono" style={{ fontSize: "0.75rem", margin: 0, letterSpacing: 1, color: "var(--arts)" }}>Way of the Arts (Craft)</h4>
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {rubricData.arts.map((m) => (
                  <div key={m.name} style={{ display: "flex", flexDirection: "column", gap: 3, borderBottom: "1px solid rgba(255,255,255,0.03)", paddingBottom: 6 }}>
                    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                      <span className="mono" style={{ fontSize: "0.75rem", fontWeight: 600 }}>{m.name}</span>
                      <span className="mono" style={{ fontSize: "var(--text-caption)", color: weightColor(m.weight), background: "rgba(0,0,0,0.25)", padding: "1px 5px", borderRadius: 4, whiteSpace: "nowrap" }}>
                        {m.dir === "lower" ? "↓" : "↑"} warn:{fmtT(m, m.warn)} · fail:{fmtT(m, m.fail)} · w{m.weight.toFixed(0)}
                      </span>
                    </div>
                    <span style={{ fontSize: "var(--text-caption)", color: "var(--muted-foreground)", lineHeight: 1.4 }}>{m.desc}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Composite & Derived Metrics — the headline numbers and where they come from */}
          <div className="glass" style={{ borderRadius: 18, padding: 24, borderLeft: "3px solid var(--brush)", background: "rgba(255,255,255,0.01)" }}>
            <h3 className="mono" style={{ margin: "0 0 10px", fontSize: "0.85rem", letterSpacing: 1.5, textTransform: "uppercase", color: "var(--foreground)" }}>Composite & Headline Metrics</h3>
            <p className="mono" style={{ margin: "0 0 14px", fontSize: "0.75rem", lineHeight: 1.7, color: "var(--muted-foreground)" }}>
              The hero numbers on the Overview cards (Est. Agent Time Saved, Kill Chains Disrupted, …) are
              <strong style={{ color: "var(--foreground)" }}> computed independently by scouts — they do NOT feed the pillar status</strong>.
              Pillar status is only the worst-tier rollup of the graded metrics above (no blended score exists). Composites below are themselves
              single metrics: some graded (Architecture Grade, Vault Health), some informational (Subagent ROI, the Est. savings trio).
            </p>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 10 }}>
              {[
                { n: "Est. Agent Hours Saved (Bow hero, calibration-gated)", f: "Completed, explicitly approved backlog items, each timed started→completed and weighted by task-kind coefficients. Until 20 real samples calibrate it, the hero slot falls back to Complexity-Weighted Throughput (real data)." },
                { n: "Cost Savings (Brush hero, measured)", f: "Cost-per-task improvement vs last week × this week's task volume — real spend telemetry. A raw spend drop is NOT counted (less work ≠ savings). The old estimated routing-savings component ($0.05/run, no sample source) was removed; this is now a measured metric. Falls back to Cost per Task only if there's no prior-week baseline." },
                { n: "Craft Improvements (Arts hero, measured)", f: "Real count of discrete craft wins this week — skill promotions plus completed arts backlog items. Replaced the former synthetic 'Est. Human Hours Saved' (real deltas × hours coefficients with no sample source). Vibe-alignment and doc-parity deltas appear in the breakdown and as their own metrics. Falls back to Knowledge Vault Health only if the source is unavailable." },
                { n: "Subagent ROI Index (graded, w2)", f: "100 × (successful sessions ÷ subagent spawns) × cost penalty. Penalty kicks in when avg cost per spawn exceeds the $0.10 benchmark. Capped at 100." },
                { n: "Architecture Grade (graded, w3)", f: "Weighted category rubric from architecture_scorecard.json — structure, boundaries, doc parity, hygiene categories each scored and weight-averaged." },
                { n: "Security Posture Score (graded, w2)", f: "Weighted checklist across scanning, supply chain, skill vetting, and PII handling." },
                { n: "Knowledge Vault Health (graded, w2)", f: "100 minus penalties for pending raw notes, orphaned articles, stale articles, and empty topic domains." },
                { n: "Metric Coverage (informational)", f: "Graded-and-live metrics ÷ total gradeable, per pillar. Low coverage = the pillar status rests on thin data." },
              ].map((c) => (
                <div key={c.n} style={{ padding: "10px 12px", borderRadius: 10, background: "rgba(0,0,0,0.2)", border: "1px solid rgba(255,255,255,0.05)" }}>
                  <div className="mono" style={{ fontSize: "0.75rem", fontWeight: 700, marginBottom: 4, color: "var(--brush)" }}>{c.n}</div>
                  <div style={{ fontSize: "var(--text-caption)", color: "var(--muted-foreground)", lineHeight: 1.5 }}>{c.f}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </section>
  )
}

// ── Horizontal labeled bars for metric contribution attribution ───────────────
function ContributionBars({ data, color }: { data: { project: string; value: number }[]; color: string }) {
  if (!data.length) {
    return <span style={{ fontSize: "var(--text-caption)", color: "var(--muted-foreground)" }}>not attributable</span>
  }
  const max = Math.max(...data.map((d) => Math.abs(d.value)), 1)
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      {data.map((d) => (
        <div key={d.project} style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <span className="mono" style={{ fontSize: "var(--text-caption)", color: "var(--muted-foreground)", width: 78, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", textAlign: "right" }} title={d.project}>{d.project}</span>
          <div style={{ flex: 1, height: 12, background: "rgba(255,255,255,0.05)", borderRadius: 3 }}>
            <motion.div initial={{ width: 0 }} animate={{ width: `${(Math.abs(d.value) / max) * 100}%` }}
              transition={{ duration: 0.6, ease: "easeOut" }}
              style={{ height: "100%", background: color, borderRadius: 3, boxShadow: `0 0 10px ${color}bb` }} />
          </div>
          <span className="mono" style={{ fontSize: "var(--text-caption)", color, width: 56, textAlign: "right" }}>{d.value.toLocaleString()}</span>
        </div>
      ))}
    </div>
  )
}

// ── Metric detail modal ───────────────────────────────────────────────────────
interface MetricModalProps {
  metric: FlatMetric
  color: string
  contributions: { project: string; value: number }[]
  scopeLabel: string
  onClose: () => void
  dojoProps?: DojoProps
}

function MetricModal({ metric, color, contributions, scopeLabel, onClose, dojoProps }: MetricModalProps) {
  const env = metric.env
  const doc = METRIC_DOCS[metric.key]

  return (
    <div
      style={{ position: "fixed", inset: 0, background: "rgba(5,5,5,0.82)", backdropFilter: "blur(8px)", zIndex: 100, display: "flex", alignItems: "center", justifyContent: "center", padding: 24 }}
      onClick={onClose}
    >
      <motion.div
        initial={{ scale: 0.94, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        exit={{ scale: 0.94, opacity: 0 }}
        transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
        onClick={(e) => e.stopPropagation()}
        className="glass"
        style={{ borderRadius: 28, padding: 32, width: "100%", maxWidth: 620, position: "relative",
          border: `1px solid ${color}22`, borderTop: `3px solid ${color}66` }}
      >
        <button
          onClick={onClose}
          style={{ position: "absolute", top: 20, right: 20, background: "none", border: "none", cursor: "pointer", color: "var(--muted-foreground)", padding: 6, borderRadius: "50%" }}
          onMouseEnter={(e) => (e.currentTarget.style.color = "white")}
          onMouseLeave={(e) => (e.currentTarget.style.color = "var(--muted-foreground)")}
        >
          <X size={18} />
        </button>

        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 20 }}>
          <Info size={20} style={{ color }} />
          <span className="mono" style={{ fontSize: "0.75rem", fontWeight: 700, letterSpacing: 2, textTransform: "uppercase", color }}>Telemetry Inspector</span>
        </div>

        <div style={{ background: "rgba(0,0,0,0.35)", border: "1px solid rgba(255,255,255,0.06)", borderRadius: 16, padding: "18px 20px", marginBottom: 18 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
            <span style={{ fontSize: "var(--text-caption)", color: "var(--muted-foreground)", textTransform: "uppercase", letterSpacing: 1 }}>{metric.group}</span>
            <span className="mono" style={{ marginLeft: "auto", fontSize: "var(--text-caption)", fontWeight: 700, color: tierColor(env.tier), border: `1px solid ${tierColor(env.tier)}44`, padding: "1px 6px", borderRadius: 4 }}>{env.tier}</span>
          </div>
          <div style={{ fontSize: "1.05rem", fontWeight: 600, marginBottom: doc ? 6 : 10 }}>{metricLabel(metric.key)}</div>
          {doc?.what && (
            <p style={{ fontSize: "0.75rem", color: "var(--muted-foreground)", lineHeight: 1.5, margin: "0 0 10px" }}>{doc.what}</p>
          )}
          <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
            <span className="mono" style={{ fontSize: "2rem", fontWeight: 700, color }}>{env.is_simulated ? "—" : env.val}</span>
            {env.delta && !env.is_simulated && (
              <span style={{ display: "flex", alignItems: "center", gap: 4, fontSize: "0.75rem", color: "var(--muted-foreground)" }}>
                <TrendMark trend={env.trend} />
                {env.delta}
              </span>
            )}
          </div>
        </div>

        {!env.is_simulated && (
          <div style={{ display: "flex", gap: 16, marginBottom: 18, flexWrap: "wrap" }}>
            <div style={{ flex: "1 1 200px", minWidth: 180 }}>
              <div style={{ fontSize: "var(--text-caption)", color: "var(--muted-foreground)", textTransform: "uppercase", letterSpacing: 1, marginBottom: 6 }}>History</div>
              <div style={{ padding: "10px 0" }}>
                {env.history && env.history.length >= 2
                  ? <Sparkline history={env.history} color={color} />
                  : <span style={{ fontSize: "var(--text-caption)", color: "var(--muted-foreground)" }}>no trend yet</span>}
              </div>
            </div>
            <div style={{ flex: "1 1 220px", minWidth: 200 }}>
              <div style={{ fontSize: "var(--text-caption)", color: "var(--muted-foreground)", textTransform: "uppercase", letterSpacing: 1, marginBottom: 6 }}>{scopeLabel}</div>
              <div style={{ padding: "10px 0" }}>
                <ContributionBars data={contributions} color={color} />
              </div>
            </div>
          </div>
        )}

        {env.mitigation_command && (() => {
          const urgent = !!env.flagged
          const accent = urgent ? "var(--sword)" : "var(--muted-foreground)"
          return (
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
                <Terminal size={14} style={{ color: accent }} />
                <span style={{ fontSize: "0.75rem", fontWeight: 700, textTransform: "uppercase", letterSpacing: 1, color: accent }}>
                  {urgent ? "Needs attention. Run this skill." : "Suggested skill"}
                </span>
                {env.mitigation_skill && (
                  <span className="mono" style={{ marginLeft: "auto", fontSize: "var(--text-caption)", background: urgent ? "rgba(239,68,68,0.12)" : "rgba(255,255,255,0.06)", color: accent, padding: "2px 7px", borderRadius: 4 }}>{env.mitigation_skill}</span>
                )}
              </div>
              <p style={{ fontSize: "0.75rem", color: "var(--muted-foreground)", lineHeight: 1.5, margin: "0 0 8px" }}>
                {urgent && <span style={{ color: "var(--sword)" }}>Past safe range. </span>}
                {doc?.fix ?? (urgent ? "Copy the command and run the skill." : "Run this skill to dig into or improve this metric.")}
              </p>
              {(() => {
                const isActiveExec = dojoProps?.execCommand != null && dojoProps.execCommand === env.mitigation_command
                const execRunning  = isActiveExec && dojoProps?.execStatus === 'running'
                const execDone     = isActiveExec && dojoProps?.execStatus === 'done'
                const execError    = isActiveExec && dojoProps?.execStatus === 'error'
                return (
                  <div style={{ background: "rgba(0,0,0,0.4)", border: "1px solid rgba(255,255,255,0.06)", borderRadius: 12, padding: "12px 14px", display: "flex", alignItems: "center", gap: 10 }}>
                    <code className="mono" style={{ fontSize: "0.75rem", color: "rgba(255,255,255,0.85)", flex: 1, wordBreak: "break-all" }}>{env.mitigation_command}</code>
                    <button
                      disabled={execRunning || !dojoProps}
                      onClick={() => { if (!execRunning) dojoProps?.exec(env.mitigation_command!) }}
                      className="mono"
                      style={{ background: "rgba(255,255,255,0.06)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 8, padding: "7px 10px", cursor: execRunning || !dojoProps ? "not-allowed" : "pointer", color: execDone ? "#4ade80" : execError ? "#ef4444" : "var(--muted-foreground)", flexShrink: 0, fontSize: "0.75rem", opacity: !dojoProps ? 0.4 : 1 }}
                    >
                      {execRunning ? "⏳" : execDone ? "✓" : execError ? "✗" : "⚡ Run"}
                    </button>
                  </div>
                )
              })()}
            </div>
          )
        })()}

        <button onClick={onClose} className="mono"
          style={{ marginTop: 18, width: "100%", fontSize: "0.75rem", letterSpacing: 1, textTransform: "uppercase",
            color, background: `${color}0a`, border: `1px solid ${color}30`, borderRadius: 10, padding: "9px 0", cursor: "pointer" }}>
          Close
        </button>
      </motion.div>
    </div>
  )
}

// ── App root ─────────────────────────────────────────────────────────────────
let versionRequest: Promise<VersionStatus | undefined> | undefined

export default function App() {
  const [mode, setMode] = useState<"landing" | "dashboard">(() => {
    if (typeof window !== "undefined") {
      const q = window.location.search.toLowerCase()
      const h = window.location.hash.toLowerCase()
      const p = window.location.pathname.toLowerCase()
      if (q.includes("landing") || h.includes("landing") || p.includes("landing")) {
        return "landing"
      }
    }
    return "dashboard"
  })
  const [loaded, setPayload] = useState<WIDPayload | null>(null)
  const [demoPro, setDemoPro] = useState(false)
  const [liveVersion, setLiveVersion] = useState<VersionStatus>()
  const [loadedAt, setLoadedAt] = useState<number | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [view, setView] = useState<View>("overview")
  const [selected, setSelected] = useState<{ metric: FlatMetric; color: string } | null>(null)
  const [dismissed, setDismissed] = useState<Set<string>>(new Set())
  const dojoProps = useDojo()
  const isDemo = typeof window !== "undefined" && (
    window.location.search.toLowerCase().includes("demo") ||
    window.location.hash.toLowerCase().includes("demo") ||
    window.location.pathname.toLowerCase().includes("demo")
  )

  // The hosted demo previews either tier; an install always follows its own license.
  const payload = loaded && isDemo ? { ...loaded, license: { tier: demoPro ? "pro" as const : "free" as const } } : loaded

  useEffect(() => {
    if (isDemo) return
    let active = true
    versionRequest ??= fetchVersionStatus()
    void versionRequest.then((version) => { if (active) setLiveVersion(version) })
    return () => { active = false }
  }, [isDemo])

  useEffect(() => {
    const load = () => loadPayload().then((p) => { setPayload(p); setLoadedAt(Date.now()) }).catch((e) => setErr(String(e)))
    load()
    const id = setInterval(load, 60_000)
    return () => clearInterval(id)
  }, [])

  // Re-fetch after a skill exec completes — refresh_dashboard.py runs in ~3s,
  // so wait 4s before polling so the new wid_payload.json is ready.
  useEffect(() => {
    if (dojoProps.execStatus !== 'done') return
    const t = setTimeout(() => {
      loadPayload().then((p) => { setPayload(p); setLoadedAt(Date.now()) }).catch(() => {})
    }, 4000)
    return () => clearTimeout(t)
  }, [dojoProps.execStatus])

  if (mode === "landing") {
    return <LandingPage onOpenDashboard={() => setMode("dashboard")} />
  }

  if (err) return <div className="mono" style={{ color: "var(--sword)", padding: 40 }}>Failed to load wid_payload.json: {err}</div>
  if (!payload) return (
    <div style={{ display: "flex", minHeight: "100vh", background: "var(--background)" }}>
      <aside className="glass" style={{ width: 230 }} />
      <main style={{ flex: 1, padding: "2rem 2.5rem" }}>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(340px, 1fr))", gap: 18 }}>
          {(["sword", "bow", "brush", "arts"] as const).map((pk) => (
            <div key={pk} className={`glass-${pk}-card metric-graded`}
              style={{ borderRadius: 24, padding: "26px 28px", height: 220 }} />
          ))}
        </div>
      </main>
    </div>
  )

  const dismiss = (id: string) => setDismissed((prev) => new Set(prev).add(id))
  const openReflex = (r: Reflex) => { const hit = reflexMetric(payload, r); if (hit) setSelected(hit) }
  const stuckReflexIds = new Set(
    (payload.remediation_efficacy?.stuck_remediations ?? []).map(s => s.reflex_id)
  )
  const reflexProps = { dismissed, onDismiss: dismiss, onSelect: openReflex, dojoProps, stuckReflexIds, lastAutoRemediationPillar: dojoProps.lastAutoRemediationPillar, isDemo }

  // Payload freshness: age at the moment we fetched it (refreshed by the 60s
  // poll — keeps render pure, no Date.now() during render)
  const payloadAgeMin = (() => {
    if (loadedAt == null) return null
    const t = new Date(payload.timestamp)
    if (Number.isNaN(t.getTime())) return null
    return Math.round((loadedAt - t.getTime()) / 60_000)
  })()

  const { live, sim } = liveSimCounts(Object.fromEntries(
    Object.entries(payload.pillars).filter(([pk]) => isPillarUnlocked(payload, pk as PillarKey)),
  ) as WIDPayload["pillars"])
  const reflexCrit = (payload.reflexes ?? []).filter((r) => r.tier === "CRITICAL" && isReflexUnlocked(payload, r.id) && !dismissed.has(r.id)).length

  let modalContributions: { project: string; value: number }[] = []
  let modalScopeLabel = "By project"
  if (selected) {
    const key = selected.metric.key
    const proj = Object.entries(payload.by_project)
      .filter(([, i]) => i.has_data && i.metrics && i.metrics[key] != null)
      .map(([name, i]) => ({ project: name, value: i.metrics![key] }))
      .sort((a, b) => Math.abs(b.value) - Math.abs(a.value))
    const eco = proj.length ? [] : Object.entries(payload.by_platform)
      .map(([name, pillars]) => ({ project: name, value: platformMetricVal(pillars, key) }))
      .filter((d) => d.value !== 0)
      .sort((a, b) => Math.abs(b.value) - Math.abs(a.value))
    const sysVal = num(selected.metric.env.val)
    const sys = (proj.length || eco.length || selected.metric.env.is_simulated || !sysVal)
      ? [] : [{ project: "all systems", value: sysVal }]
    modalContributions = proj.length ? proj : eco.length ? eco : sys
    if (proj.length) modalScopeLabel = "By project"
    else if (eco.length) modalScopeLabel = "By ecosystem"
    else if (sys.length) modalScopeLabel = "System-wide"
    else modalScopeLabel = "By project"
  }

  const navItems: { key: View; label: string; glyph: string; accent: string }[] = [
    { key: "overview", label: "Overview", glyph: "☯", accent: "var(--overview)" },
    ...ORDERED_PILLARS.map((p) => ({ key: p.key as View, label: p.label, glyph: p.glyph, accent: p.accent })),
    { key: "reports", label: "Reports", glyph: "📜", accent: "var(--arts)" },
  ]

  return (
    <div style={{ display: "flex", flexDirection: "column", minHeight: "100vh", background: "var(--background)", color: "var(--foreground)" }}>
      {/* FREE DEMO Banner — only rendered in hosted demo mode */}
      {isDemo && (
        <div className="demo-bar">
          <strong>Demo</strong>
          <span>Synthetic sample data. Nothing here was measured.</span>
          <div role="group" aria-label="Version shown">
            <button type="button" aria-pressed={!demoPro} onClick={() => setDemoPro(false)}>Free</button>
            <button type="button" aria-pressed={demoPro} onClick={() => setDemoPro(true)}>Pro</button>
          </div>
          <a href="../">Back to site</a>
          <a href="https://jemakaib1.gumroad.com/l/sqwomh" target="_blank" rel="noopener noreferrer">Get Pro for $199</a>
        </div>
      )}

      <div style={{ display: "flex", flex: 1, minHeight: 0 }}>
        <aside className={`glass`} style={{ width: 230, padding: "1.5rem 1rem", display: "flex", flexDirection: "column", gap: 8, borderRadius: 0, position: "relative", overflow: "hidden",
            borderTop: `2px solid ${navItems.find(n => n.key === view)?.accent ?? "var(--sword)"}`,
            transition: "border-top-color 0.4s ease, box-shadow 0.4s ease" }}>
        <div className="side-brand" style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 20, position: "relative", zIndex: 1,
          paddingBottom: 14, borderBottom: "1px solid rgba(255,255,255,0.06)" }}>
          <img src={logoImg} alt="Order Samurai Logo" style={{ height: 52, width: "auto", objectFit: "contain", borderRadius: 6, background: "#000" }} />
          <span className="mono" style={{ fontSize: "0.85rem", letterSpacing: 2, color: "var(--sword)", fontWeight: 700,
            }}>ORDER&nbsp;SAMURAI</span>
        </div>
        {navItems.map((p) => {
          const on = p.key === view
          return (
            <button key={p.key} onClick={() => setView(p.key)} className={on ? undefined : "nav-btn-inactive"}
              style={{
                display: "flex", alignItems: "center", gap: 12, padding: "0.85rem 1rem", borderRadius: 16, cursor: "pointer",
                textTransform: "uppercase", letterSpacing: 1.5, fontSize: "0.8rem", textAlign: "left", transition: "0.3s",
                background: on ? "rgba(255,255,255,0.04)" : "transparent",
                color: on ? p.accent : "var(--muted-foreground)",
                border: `1px solid ${on ? `${p.accent}55` : "transparent"}`,
                boxShadow: on ? `0 0 18px ${p.accent}30, inset 0 0 14px ${p.accent}0c` : "none",
              }}>
              <NavIcon k={p.key as GlyphKey} size={18} /> {p.label}
              {p.key !== "overview" && p.key !== "reports" && !isPillarUnlocked(payload, p.key) && <span className="pro-tag">Pro</span>}
            </button>
          )
        })}
        <div style={{ marginTop: "auto", fontSize: "0.75rem", color: "var(--muted-foreground)", lineHeight: 1.6,
          borderTop: "1px solid rgba(255,255,255,0.06)", paddingTop: 14 }}>
          {reflexCrit > 0 && (
            <button onClick={() => setView("overview")} className="mono"
              style={{ display: "flex", alignItems: "center", gap: 6, color: "#ef4444", background: "rgba(239,68,68,0.10)", border: "1px solid #ef4444", borderRadius: 8, padding: "4px 8px", marginBottom: 8, cursor: "pointer", width: "100%" }}>
              <Zap size={12} /> {reflexCrit} CRITICAL REFLEX{reflexCrit > 1 ? "ES" : ""}
            </button>
          )}
          {isDemo ? (
            <div>{live} sample metrics</div>
          ) : (payload.window?.records ?? 0) === 0 ? (
            <>
              <div className="mono" style={{ color: "var(--muted-foreground)" }}>0 LIVE</div>
              <div className="mono" style={{ color: "rgba(255,255,255,0.4)" }}>COLD START</div>
            </>
          ) : (
            <>
              <div className="mono" style={{ color: "var(--bow)" }}>{live} LIVE</div>
              <div className="mono">{sim} SIMULATED</div>
            </>
          )}
          {!isDemo && <div className="mono" style={{ marginTop: 6, color: dojoProps.connected ? "rgba(34,197,94,0.8)" : "rgba(255,255,255,0.2)" }}>
            {dojoProps.connected
              ? <><span>●</span>{" DOJO ONLINE"}</>
              : "○ DOJO OFFLINE"}
          </div>}
          <a href="mailto:support@agentica-llc.biz" className="mono" style={{ display: "block", marginTop: 8, fontSize: "0.75rem", color: "rgba(255,255,255,0.4)", textDecoration: "none" }}>
            🐛 Bug Report: support@agentica-llc.biz
          </a>
        </div>
      </aside>

      <main  style={{ flex: 1, padding: "2rem 2.5rem", overflow: "auto", minWidth: 0 }}>
        {/* Stale-data banner — refresh runs every ~15 min, so >2h means the refresh
            pipeline is down. A corner badge alone was missable: the 2026-06-14 outage
            left the dashboard silently showing 4-day-old data. This makes it unmissable.
            Never rendered in isDemo: a static demo payload can't go "stale". */}
        {!isDemo && payloadAgeMin != null && payloadAgeMin > 120 && (
          <div className="mono" role="alert" style={{
            marginBottom: 16, padding: "11px 16px", borderRadius: 8,
            border: "1px solid var(--sword)", background: "rgba(239,68,68,0.09)",
            color: "var(--sword)", fontSize: "0.75rem", display: "flex",
            alignItems: "center", gap: 12, flexWrap: "wrap",
          }}>
            <span style={{ fontWeight: 700, letterSpacing: 1.5 }}>⚠ STALE DATA</span>
            <span style={{ color: "rgba(255,255,255,0.78)" }}>
              Dashboard last refreshed{" "}
              {payloadAgeMin < 1440 ? `${Math.round(payloadAgeMin / 60)}h` : `${Math.round(payloadAgeMin / 1440)}d`} ago —
              the refresh pipeline may be down. Metrics below may not reflect current system state.
            </span>
          </div>
        )}
        <UpdateBanner version={resolveVersionStatus(liveVersion, payload.version)} isDemo={isDemo} />
        <header style={{ display: "flex", alignItems: "baseline", gap: 20, marginBottom: 14, flexWrap: "wrap",
          borderBottom: "1px solid rgba(255,255,255,0.055)", paddingBottom: 12 }}>
          <h1 style={{ fontSize: "1rem", letterSpacing: 1, margin: 0, whiteSpace: "nowrap",
            textShadow: `0 0 40px ${navItems.find(n => n.key === view)?.accent ?? "transparent"}22`,
            transition: "text-shadow 0.4s ease" }}>ORDER SAMURAI · GOVERNANCE</h1>
          {view !== "overview" && view !== "reports" && (
            <span className="mono" style={{
              fontSize: "0.75rem", letterSpacing: 2, padding: "2px 8px", borderRadius: 5,
              color: navItems.find(n => n.key === view)?.accent,
              border: `1px solid ${navItems.find(n => n.key === view)?.accent ?? "transparent"}40`,
              background: `${navItems.find(n => n.key === view)?.accent ?? "transparent"}0a`,
            }}>
              {navItems.find(n => n.key === view)?.label.toUpperCase()}
            </span>
          )}
          <span className="mono" style={{ fontSize: "0.75rem", display: "inline-flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
            {HARNESS_CONFIG.map((h, idx) => {
              const count = payload.record_counts?.[h.key] ?? 0
              const isLast = idx === HARNESS_CONFIG.length - 1
              return (
                <span key={h.key} style={{ color: "var(--muted-foreground)" }}>
                  <span style={{ color: h.color, fontWeight: 600 }}>{h.label}</span>
                  {" · "}
                  <span style={{ color: count > 0 ? "var(--foreground)" : "var(--muted-foreground)" }}>{count}</span>
                  {" "}{h.unit}
                  {!isLast && <span style={{ color: "rgba(255,255,255,0.15)", marginLeft: 10 }}>|</span>}
                </span>
              )
            })}
          </span>
          <span className="mono" style={{ marginLeft: "auto", fontSize: "var(--text-caption)", color: "var(--muted-foreground)" }}>Last 7 days</span>
        </header>

        <AnimatePresence>
          <motion.div
            key={view}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.18, ease: "easeOut" }}
          >
            {view === "overview" && <Overview payload={payload} onSelect={setView} reflexProps={reflexProps} onUnlock={() => { if (!isDemo) setMode("landing") }} />}
            {view === "reports" && <Reports payload={payload} />}
            {view !== "overview" && view !== "reports" && (
              <PillarPage payload={payload} pk={view} reflexProps={reflexProps} onSelectMetric={setSelected} dojoProps={isDemo ? undefined : dojoProps} />
            )}
          </motion.div>
        </AnimatePresence>
      </main>

      <AnimatePresence>
        {selected && (
          <MetricModal metric={selected.metric} color={selected.color}
            contributions={modalContributions} scopeLabel={modalScopeLabel} onClose={() => setSelected(null)} dojoProps={dojoProps} />
        )}
      </AnimatePresence>
      </div>
    </div>
  )
}

// ── Overview page ─────────────────────────────────────────────────────────────
function Overview({ payload, onSelect, reflexProps, onUnlock }: { payload: WIDPayload; onSelect: (v: View) => void; reflexProps: ReflexProps; onUnlock: () => void }) {
  const isPro = isProEntitled(payload)
  const scores = scoreMap(payload, "window")

  return (
    <section className="page-enter">
      <h2 style={{ fontSize: "1.25rem", margin: "0 0 16px" }}>Overview</h2>
      <div style={{ display: "grid", gap: 10 }}>
        {ORDERED_PILLARS.map((p) => {
          const hero = resolveHero(payload.pillars[p.key], p)
          const open = isPillarUnlocked(payload, p.key)
          return (
            <button key={p.key} type="button" className={`glass-${p.key} pillar-row`} data-pillar-row={p.key}
              aria-label={`Open ${p.label}, ${p.category}${open ? "" : ", part of Pro"}`} onClick={() => onSelect(p.key)}>
              <span className="pillar-row-name">
                <NavIcon k={p.key as GlyphKey} size={24} color={p.accent} />
                <span>
                  <strong style={{ color: p.accent }}>{p.label}</strong>
                  <small>{p.category}</small>
                </span>
              </span>
              {open ? <>
                <span className="pillar-row-hero" title={hero.desc}>
                  <ScoreNumber score={hero.val} color={p.accent} calibrated={hero.calibrated} />
                  <ScoreDelta delta={hero.delta} />
                  <small>{hero.label}{hero.fallbackActive && " (interim)"}</small>
                </span>
                <PillarStatus rollup={scores[p.key].rollup} />
              </> : <>
                <span className="pillar-row-hero"><small>{hero.label} and more</small></span>
                <span className="pro-tag">Pro</span>
              </>}
              <ChevronRight size={18} aria-hidden style={{ color: "var(--muted-foreground)" }} />
            </button>
          )
        })}
      </div>
      <div style={{ marginTop: 24 }}>
        <ReflexPanel reflexes={(payload.reflexes ?? []).filter((r) => isReflexUnlocked(payload, r.id))} na={visibleAttention(payload)} {...reflexProps} />
      </div>

      {isPro ? (
        <div style={{ marginTop: 40 }}>
          <RemediationPanel eff={payload.remediation_efficacy} />
        </div>
      ) : (
        <p className="pro-line">
          Repair and Dojo history is part of Pro.{" "}
          <a href="https://jemakaib1.gumroad.com/l/sqwomh" target="_blank" rel="noopener noreferrer" onClick={onUnlock}>Get Pro for $199, one time</a>
        </p>
      )}

    </section>
  )
}
