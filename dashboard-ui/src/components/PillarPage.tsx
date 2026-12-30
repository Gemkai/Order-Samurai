import { useState } from "react"
import { SlimMeter } from "@/components/PillarWidgets"
import { PILLARS, type PillarKey, type WIDPayload } from "@/types"
import { flatten, metricLabel, type FlatMetric } from "@/lib/data"
import { isPillarUnlocked, num, resolveHero } from "@/lib/metrics"
import { activeMetrics, attachDetails, bySeverity, cardState, formatReading, thresholdDistance, type CardState } from "@/lib/metric-detail"
import { displayScore, metricPolicy, metricReading, retiredMetric } from "@/lib/metric-policy"
import { ScoreNumber, ScoreDelta, PillarStatus, TierMixMini, TrendBadge, StatusBadge } from "@/components/helpers"
import { NavIcon } from "@/components/NavIcon"
import { pillarBrief } from "@/lib/pillar-brief"
import { metricStatus, needsAttention } from "@/lib/slo"
import { tint } from "@/components/helper-values"

/** What a Free install sees in place of a Pro pillar: what the pillar covers, and no readings. */
function ProPillar({ payload, pk }: { payload: WIDPayload; pk: PillarKey }) {
  const meta = PILLARS.find((p) => p.key === pk)!
  const names = activeMetrics(payload.pillars, pk).map((m) => metricLabel(m.key)).sort()
  return (
    <section className="page-enter">
      <div className={`glass-${pk} pro-pillar`}>
        <h2 style={{ color: meta.accent }}>{meta.label} is part of Pro</h2>
        <p>{meta.category} metrics for this machine. Free includes the full Security pillar, every guard and <code>samurai audit</code>.</p>
        <ul>{names.map((n) => <li key={n}>{n}</li>)}</ul>
        <a href="https://jemakaib1.gumroad.com/l/sqwomh" target="_blank" rel="noopener noreferrer">Get Pro for $199, one time</a>
        <p>Already have a key? Run <code>samurai activate</code>.</p>
      </div>
    </section>
  )
}

type PillarPageProps = {
  payload: WIDPayload; pk: PillarKey
  onSelectMetric: (s: { metric: FlatMetric; color: string; related?: FlatMetric[] }) => void
}

export function PillarPage(props: PillarPageProps) {
  return isPillarUnlocked(props.payload, props.pk)
    ? <UnlockedPillarPage {...props} />
    : <ProPillar payload={props.payload} pk={props.pk} />
}

function UnlockedPillarPage({ payload, pk, onSelectMetric }: PillarPageProps) {
  const [selectedTier, setSelectedTier] = useState<string | null>(null)

  const meta = PILLARS.find((p) => p.key === pk)!

  // Swap both pillars + score when tier selected; fall back to combined view
  const tierPillars = selectedTier ? payload.by_tier?.[selectedTier] : undefined
  const activePillars = tierPillars ?? payload.pillars

  const metrics = flatten(activePillars, pk)

  const baseSc = (selectedTier ? payload.by_tier_scores?.[selectedTier]?.[pk] : undefined)
    ?? payload.category_scores[pk]
  const sc = displayScore(metrics, pk, baseSc)

  const tierMix = payload.tier_mix?.[pk]
  const hero = resolveHero(activePillars[pk], meta)

  const historical = metrics.filter((m) => retiredMetric(pk, m.key))
  const { cards: unordered, related } = attachDetails(activeMetrics(activePillars, pk), pk)
  const cards = bySeverity(unordered)
  const brief = pillarBrief(metrics, pk)
  const extras = !!hero.delta || !!hero.estimate || (!hero.fallbackActive && !!hero.detail)
  const select = (metric: FlatMetric) => onSelectMetric({ metric, color: meta.accent, related: related.get(metric.key) ?? [] })

  return (
    <section key={pk} className="page-enter">
      {/* Title, then the hero reading, what the pillar comes to, and the state of its metrics. */}
      <div className={`glass-${pk} pillar-overview`} data-testid="pillar-overview-card"
        style={{ borderRadius: "var(--corner-l)", padding: "14px 20px", marginBottom: 14 }}>
        <div data-testid="pillar-overview-title" className="pillar-overview-title">
          <NavIcon k={pk} size={24} color={meta.accent} />
          <h2 style={{ fontSize: "1.15rem", margin: 0, color: meta.accent }}>Way of the {meta.label}</h2>
          <span style={{ marginLeft: "auto" }}>
            {/* Worst-metric tier + passing fraction: there is no blended pillar score. */}
            <PillarStatus rollup={sc.rollup} />
          </span>
        </div>

        <div data-testid="pillar-overview-measure" className="pillar-overview-measure">
          <div className="tip-wide" data-tip={hero.desc} tabIndex={hero.desc ? 0 : undefined} aria-description={hero.desc}
            style={{ width: "fit-content", fontSize: "var(--text-caption)", color: "var(--muted-foreground)", marginBottom: 6,
              cursor: hero.desc ? "help" : undefined,
              borderBottom: hero.desc ? "1px dotted var(--line-strong)" : undefined, paddingBottom: 1 }}>
            {hero.label || `${meta.category} Status`}{hero.fallbackActive && " · interim"}
          </div>
          <ScoreNumber score={hero.val} color="var(--foreground)" calibrated={hero.calibrated} />
          {extras && (
            <div data-testid="pillar-hero-extras" className="mono"
              style={{ marginTop: 6, display: "flex", flexWrap: "wrap", alignItems: "center", gap: "2px 8px",
                fontSize: "var(--text-caption)", color: "var(--muted-foreground)" }}>
              {!!hero.delta && <ScoreDelta delta={hero.delta} lowerIsBetter={hero.lowerIsBetter ?? pk === "sword"} />}
              {hero.estimate && <span className="estimate-mark">ESTIMATE</span>}
              {/* A short detail reads inline; a long methodology note goes behind a focusable "method" tip. */}
              {hero.detail && !hero.fallbackActive && (hero.detail.length <= 60
                ? <span>{hero.detail}</span>
                : <span className="tip-wide" data-tip={hero.detail} tabIndex={0} aria-label={hero.detail}
                    style={{ cursor: "help", borderBottom: "1px dotted var(--line-strong)" }}>method</span>)}
            </div>
          )}
        </div>

        <p data-testid="pillar-executive-summary" className="pillar-overview-summary"
          style={{ margin: 0, fontSize: "var(--text-body)", lineHeight: 1.55, color: "var(--text-soft)" }}>
          <span style={{ color: "var(--foreground)" }}>{brief.bluf}</span>{brief.also && ` ${brief.also}`}
        </p>

        <MetricStates cards={cards} />

        {/* The tier split explains spend, so only Brush carries it. */}
        {pk === "brush" && tierMix?.slices && (
          <TierMixMini mix={tierMix} selectedTier={selectedTier} onSelect={payload.by_tier ? setSelectedTier : undefined} />
        )}
      </div>

      {selectedTier && (
        <div className="mono" style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 16,
          padding: "7px 14px", borderRadius: "var(--corner-m)", background: "var(--surface-1)",
          border: `1px solid ${tint(meta.accent, 27)}`, fontSize: "var(--text-caption)" }}>
          <span style={{ color: meta.accent }}>Tier filter: {selectedTier}</span>
          <span style={{ color: "var(--muted-foreground)" }}>— metrics show only sessions using this model tier. Security scans are point-in-time and stay the same.</span>
          <button
            data-tip="Clear tier filter — show all model tiers"
            onClick={() => setSelectedTier(null)}
            style={{ marginLeft: "auto", background: "none", border: "none", cursor: "pointer",
              color: "var(--muted-foreground)", fontSize: "var(--text-caption)", padding: "2px 6px" }}>
            ✕ clear
          </button>
        </div>
      )}

      <div data-testid="metric-grid" className="metric-grid">
        {cards.map((m) => (
          <MetricCard key={`${m.group}::${m.key}`} metric={m} related={related.get(m.key)} pk={pk} onSelect={select} />
        ))}
      </div>

      {historical.length > 0 && <HistoricalMetrics pk={pk} metrics={historical}
        onSelect={(metric) => onSelectMetric({ metric, color: meta.accent })} />}
    </section>
  )
}

const STATES: { state: "failing" | "warning" | CardState; label: string; color: string }[] = [
  { state: "failing", label: "failing", color: "var(--sword)" },
  { state: "warning", label: "on warning", color: "var(--warn)" },
  { state: "ok", label: "OK", color: "var(--good)" },
  { state: "untargeted", label: "no target", color: "var(--text-soft)" },
  { state: "unavailable", label: "unavailable", color: "var(--surface-3)" },
]

/** How many of the page's cards are in each state, as a thin bar and its legend. */
function MetricStates({ cards }: { cards: FlatMetric[] }) {
  const stateOf = ({ env }: FlatMetric) => {
    const state = cardState(env)
    return state === "attention" ? (env.status === "WARN" ? "warning" : "failing") : state
  }
  const parts = STATES.map((s) => ({ ...s, count: cards.filter((m) => stateOf(m) === s.state).length })).filter((s) => s.count > 0)
  return (
    <div data-testid="metric-counts" className="mono" style={{ width: 150, fontSize: "var(--text-caption)", color: "var(--text-soft)" }}>
      <div aria-hidden="true" style={{ display: "flex", gap: 2, height: 6, marginBottom: 8 }}>
        {parts.map((s) => <span key={s.state} style={{ flex: s.count, borderRadius: 2, background: s.color }} />)}
      </div>
      {parts.map((s) => <div key={s.state} style={{ lineHeight: 1.5 }}>{`${s.count} ${s.label}`} </div>)}
    </div>
  )
}

/** One reading: name and status, value and distance to its threshold, and what else belongs to it. */
function MetricCard({ metric, related = [], pk, onSelect }: {
  metric: FlatMetric; related?: FlatMetric[]; pk: PillarKey
  onSelect: (metric: FlatMetric) => void
}) {
  const { key, env } = metric
  const available = metricReading(env)
  const label = metricLabel(key)
  const status = metricStatus(env)
  return (
    <div className={`glass-${pk}-card metric-card${available && env.flagged ? " flagged" : ""}`}
      data-testid={`metric-card-${pk}.${key}`} aria-label={`${label} ${available ? "inspect evidence" : "unavailable"}`} role="group"
      // Pointer convenience only: the title button below is the keyboard and screen-reader way in.
      onClick={() => onSelect(metric)}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
        <button onClick={(e) => { e.stopPropagation(); onSelect(metric) }}
          style={{ fontSize: "var(--text-label)", lineHeight: 1.35, background: "none", border: 0, color: "inherit", padding: 0, textAlign: "left", cursor: "pointer" }}>
          {label}
        </button>
        {available && status !== "INFO" && status !== "NODATA" && <StatusBadge status={status} />}
      </div>
      <div style={{ display: "flex", alignItems: "baseline", gap: 8, flexWrap: "wrap", minWidth: 0 }}>
        {/* overflowWrap: a long value wraps inside the card instead of running over its neighbour. */}
        <span className="mono" style={{ fontSize: "1.4rem", fontWeight: 700, color: "var(--foreground)", minWidth: 0, overflowWrap: "anywhere", lineHeight: 1.15 }}>
          {available ? formatReading(env) : <span data-testid={`metric-unavailable-${metricPolicy(pk, key)?.id ?? `${pk}.${key}`}`}>Unavailable</span>}
        </span>
        {available && num(env.delta) !== 0 && <TrendBadge env={env} />}
        {available && <span style={{ marginLeft: "auto", fontSize: "var(--text-caption)", color: "var(--muted-foreground)" }}>
          {thresholdDistance(env) ?? (env.rule?.per ? `Graded per ${env.rule.per}` : "No target")}
        </span>}
      </div>
      <SlimMeter metric={metric} />
      {available && env.calibrated === false && (
        <span className="mono" tabIndex={0} onClick={(e) => e.stopPropagation()}
          data-tip={env.estimate_by_design
            ? "An estimate by design: it is modeled, with no measured samples to check it against."
            : "Not yet validated against measured samples; see metric evidence for its source and limits"}
          style={{ alignSelf: "flex-start", fontSize: "var(--text-caption)", fontWeight: 700, letterSpacing: 0.5, color: "var(--warn)",
            background: "var(--warn-bg)", border: "1px solid var(--warn-border)", borderRadius: "var(--corner-s)", padding: "1px 5px" }}>
          {env.estimate_by_design ? "ESTIMATE" : "UNCALIBRATED"}</span>
      )}
      {related.map((r) => <RelatedReading key={r.key} metric={r} pk={pk} onSelect={onSelect} />)}
    </div>
  )
}

/** Opens its own evidence, like a card. */
function RelatedReading({ metric, pk, onSelect }: { metric: FlatMetric; pk: PillarKey; onSelect: (metric: FlatMetric) => void }) {
  const { key, env } = metric
  const alert = metricReading(env) && (env.flagged || needsAttention(env))
  return (
    <div data-metric-id={`${pk}.${key}`} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, fontSize: "var(--text-caption)", color: "var(--muted-foreground)" }}>
      <button type="button" onClick={(e) => { e.stopPropagation(); onSelect(metric) }}
        style={{ background: "none", border: 0, padding: 0, color: "inherit", fontSize: "inherit", textAlign: "left", textDecoration: "underline", textDecorationColor: "var(--line-strong)", textUnderlineOffset: 3, cursor: "pointer" }}>
        {metricLabel(key)}
      </button>
      <span className="mono" style={{ color: alert ? "var(--sword)" : "var(--foreground)" }}>
        {alert && <span data-testid="related-alert" role="img" aria-label="needs attention">⚠ </span>}
        {metricReading(env) ? formatReading(env) : "Unavailable"}
      </span>
    </div>
  )
}

/** Retired readings, behind one collapsed control. Each row opens its original evidence. */
function HistoricalMetrics({ pk, metrics, onSelect }: { pk: PillarKey; metrics: FlatMetric[]; onSelect: (metric: FlatMetric) => void }) {
  const [open, setOpen] = useState(false)
  const id = `metric-history-${pk}`
  return (
    <div data-testid={id} style={{ marginTop: 14, borderTop: "1px solid var(--line)" }}>
      <button type="button" aria-expanded={open} aria-controls={`${id}-rows`} aria-label="Show historical metrics" onClick={() => setOpen((value) => !value)}
        style={{ background: "none", border: 0, padding: "10px 0", color: "var(--muted-foreground)", fontSize: "var(--text-caption)", textAlign: "left", cursor: "pointer" }}>
        <span aria-hidden>{open ? "▾" : "▸"}</span> Historical metrics · {metrics.length} retired
      </button>
      <div id={`${id}-rows`} hidden={!open}>
        <p style={{ margin: "0 0 8px", fontSize: "var(--text-caption)", color: "var(--muted-foreground)", lineHeight: 1.5 }}>
          Retired from active reporting. These historical proxies do not establish productivity, savings or system health. Original evidence remains available.
        </p>
        {metrics.map((m) => {
          const policy = metricPolicy(pk, m.key)
          const available = metricReading(m.env)
          return <div key={m.key} data-historical-metric-id={`${pk}.${m.key}`} style={{ padding: "5px 0", borderTop: "1px solid var(--line)" }}>
            <button type="button" onClick={() => onSelect(m)}
              style={{ display: "flex", justifyContent: "space-between", gap: 12, width: "100%", background: "none", border: 0, color: "var(--foreground)", fontSize: "var(--text-label)", textAlign: "left", cursor: "pointer", padding: "3px 0" }}>
              <span>{metricLabel(m.key)}</span>
              {open && <span data-testid={available ? undefined : `metric-unavailable-${policy?.id ?? `${pk}.${m.key}`}`}>{available ? formatReading(m.env) : "Unavailable"}</span>}
            </button>
            {open && <span style={{ display: "block", fontSize: "var(--text-caption)", color: "var(--muted-foreground)", lineHeight: 1.5 }}>{policy?.note}</span>}
          </div>
        })}
      </div>
    </div>
  )
}
