import { X } from "lucide-react"
import { useModal } from "@/hooks/useModal"
import { CapsuleMeter, ShareBar } from "@/components/PillarWidgets"
import { Sparkline, StatusBadge, TrendBadge } from "@/components/helpers"
import { METRIC_ADVICE, METRIC_DOCS, metricLabel, type FlatMetric } from "@/lib/data"
import { formatNumber, formatReading, splitDetail, verdict } from "@/lib/metric-detail"
import { METRIC_POLICY, metricPolicy, metricReading } from "@/lib/metric-policy"
import { hasTrend, num } from "@/lib/metrics"
import { metricStatus, needsAttention } from "@/lib/slo"
import { PILLARS, type MetricEnvelope, type PillarKey } from "@/types"

const caption: React.CSSProperties = { fontSize: "var(--text-caption)", color: "var(--muted-foreground)" }
const COLLECTED: Record<MetricEnvelope["tier"], string> = {
  AUTO: "Read directly by a scan or check.",
  DERIVED: "Calculated from recorded session activity.",
  SKILL: "Recorded by a skill when it ran.",
  SIMULATED: "A placeholder. Nothing has been measured yet.",
}

/** Everything behind one metric: how bad it is, what to do, what is behind it, its history, how it is measured. */
export function MetricDialog({ metric, pk, color, related = [], onClose }: {
  metric: FlatMetric
  pk?: PillarKey
  color: string
  /** Readings that only explain this one (metric-detail attachDetails). */
  related?: FlatMetric[]
  onClose: () => void
}) {
  const modal = useModal(onClose)
  const { key, env } = metric
  const label = metricLabel(key)
  const policy = pk ? metricPolicy(pk, key) : METRIC_POLICY.find((p) => p.metric === key)
  const retired = policy?.decision === "retire"
  const available = metricReading(env)
  const status = metricStatus(env)
  const pillar = PILLARS.find((p) => p.key === pk)
  const detail = splitDetail(env.detail)
  const history = (env.history ?? []).filter((x) => Number.isFinite(x))
  const advice = !retired && available && (env.flagged || needsAttention(env)) ? METRIC_ADVICE[key] : undefined
  const levers = env.mitigation_levers ?? []
  const shares = levers.filter((l) => (l.count ?? 0) > 0)
  const facts = [
    ...(env.failure_platforms?.length ? [`Failing: ${env.failure_platforms.join(", ")}`] : []),
    ...levers.filter((l) => l.count === null).map((l) => `${l.share}: not measured`),
    ...detail.facts,
  ]

  return (
    <dialog {...modal} aria-label={`${label} details`}>
      <div className="modal-body metric-dialog">
        <button type="button" className="modal-close" aria-label="Close" onClick={onClose}><X size={18} aria-hidden /></button>
        <div style={{ ...caption, paddingRight: 40 }}>{[pillar && `${pillar.label} · ${pillar.category}`, policy?.family ?? metric.group].filter(Boolean).join(" · ")}</div>
        <h2 style={{ margin: "2px 0 10px", paddingRight: 40, fontSize: "1.15rem", fontWeight: 600 }}>{label}</h2>

        <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
          <span className="mono" style={{ fontSize: "2rem", lineHeight: 1.1, fontWeight: 700, color, overflowWrap: "anywhere" }}>{available ? formatReading(env) : "Unavailable"}</span>
          {available && !retired && status !== "INFO" && status !== "NODATA" && <StatusBadge status={status} />}
          {available && !retired && hasTrend(env) && num(env.delta) !== 0 && <span style={{ ...caption, display: "inline-flex", gap: 6 }}><TrendBadge env={env} /> since the last check</span>}
        </div>
        {retired && <p role="note" style={{ marginTop: 8, color: "var(--bow)", fontSize: "var(--text-body)" }}>
          Retired from active reporting. This historical proxy does not establish productivity, savings or system health.
        </p>}
        <p data-testid="metric-verdict" style={{ marginTop: 6, fontSize: "var(--text-body)", color: "var(--text-strong)" }}>{verdict(env)}</p>
        {available && env.rule && !env.rule.per && (
          <div style={{ marginTop: 10, maxWidth: 280 }}><CapsuleMeter value={num(env.val)} rule={env.rule} color={color} unit={env.is_percent ? "%" : ""} /></div>
        )}

        {advice && (
          <section data-testid="metric-action">
            <h3 style={{ color: "var(--sword)" }}>What to do</h3>
            <p style={{ fontSize: "var(--text-body)" }}>{advice}</p>
          </section>
        )}

        {(detail.items.length > 0 || facts.length > 0 || related.length > 0 || shares.length > 0) && (
          <section data-testid="metric-evidence">
            <h3>What is behind it</h3>
            {shares.length > 0 && <div style={{ marginBottom: 10 }}><ShareBar levers={shares} value={num(env.val)} color={color} /></div>}
            <ul className="metric-dialog-rows">
              {facts.map((fact, i) => <li key={`fact-${i}`}>{fact}</li>)}
              {detail.items.map((item, i) => (
                <li key={`item-${i}`}>
                  <div className="mono">{item.name}</div>
                  <div style={{ color: "var(--muted-foreground)" }}>{item.facts}</div>
                </li>
              ))}
              {related.map((r) => (
                <li key={r.key} style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
                  <span>{metricLabel(r.key)}</span>
                  <span className="mono" style={{ color: metricReading(r.env) && (r.env.flagged || needsAttention(r.env)) ? "var(--sword)" : undefined }}>
                    {metricReading(r.env) && (r.env.flagged || needsAttention(r.env)) && <span role="img" aria-label="needs attention">⚠ </span>}
                    {metricReading(r.env) ? formatReading(r.env) : "Unavailable"}</span>
                </li>
              ))}
            </ul>
            {available && env.is_count && detail.items.length > 0 && detail.items.length < num(env.val) &&
              <p style={{ ...caption, marginTop: 6 }}>Showing {detail.items.length} of {formatReading(env)}.</p>}
          </section>
        )}

        {(available || retired) && history.length >= 2 && (
          <section data-testid="metric-history">
            <h3>History</h3>
            <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "6px 18px" }}>
              <Sparkline history={history} color={color} />
              <div className="mono" style={{ ...caption, lineHeight: 1.6 }}>
                <div style={{ color: "var(--foreground)" }}>{formatNumber(history[0])} → {formatNumber(history[history.length - 1])}</div>
                <div>low {formatNumber(Math.min(...history))} · high {formatNumber(Math.max(...history))} · {history.length} snapshots{env.rule?.per === "session" ? " · per session" : ""}</div>
              </div>
            </div>
          </section>
        )}

        <details data-testid="metric-about">
          <summary>How this is measured</summary>
          {METRIC_DOCS[key]?.what && <p>{METRIC_DOCS[key].what}</p>}
          {detail.notes.length > 0 && <p>{detail.notes.join(" ")}</p>}
          {retired && policy?.note && <p>{policy.note}</p>}
          {env.calibrated === false && <p>{env.estimate_by_design
            ? "An estimate by design: it is modeled, with no measured samples to check it against."
            : "Not yet validated against measured samples."}</p>}
          <p>{COLLECTED[env.tier]}</p>
        </details>
      </div>
    </dialog>
  )
}
