import type { TierMix } from "@/types"
import { PieChart } from "@/components/charts/pie-chart"
import { hasTrend } from "@/lib/metrics"
import { parseMix, TIER_MODEL_LABELS, type FlatMetric } from "@/lib/data"
import { trendColor, trendArrow, tint } from "@/components/helper-values"

const TREND_MARK: Record<string, string> = { up: "▲", down: "▼", neutral: "•" }

/** Colour a movement by whether it is favourable: a lower-is-better metric rising reads as a fall. */
function directedTrendColor(trend: string, lowerIsBetter?: boolean): string {
  if (!lowerIsBetter || (trend !== "up" && trend !== "down")) return trendColor(trend)
  return trendColor(trend === "up" ? "down" : "up")
}

export function TrendMark({ trend, lowerIsBetter }: { trend: string; lowerIsBetter?: boolean }) {
  return <span style={{ color: directedTrendColor(trend, lowerIsBetter), fontSize: "var(--text-caption)" }}>{TREND_MARK[trend] ?? TREND_MARK.neutral}</span>
}

export function TrendBadge({ env }: { env: FlatMetric["env"] }) {
  if (env.is_simulated || !hasTrend(env)) return null
  const word: Record<string, string> = { up: "rising", down: "falling", neutral: "flat" }
  return (
    <span className="mono" style={{ display: "inline-flex", alignItems: "center", gap: 4, fontSize: "var(--text-caption)", color: env.rule ? directedTrendColor(env.trend, env.rule.dir === "lower") : trendColor("neutral") }}>
      <span>{trendArrow(env.trend)}</span>
      <span>{env.delta && env.delta !== "+0.0" ? env.delta : (word[env.trend] ?? word.neutral)}</span>
    </span>
  )
}

function gradeColor(grade: string | null | undefined, fallback: string): string {
  switch (grade) {
    case "A": return "var(--good)"
    case "B": return "var(--good)"
    case "C": return "var(--warn)"
    case "D": return "var(--attention)"
    case "F": return "var(--critical)"
    default:  return fallback
  }
}

export function ScoreNumber({ score, grade, graded, total, color, big, calibrated = true }: {
  score: number | string | null
  grade?: string | null
  graded?: number
  total?: number
  color: string
  big?: boolean
  calibrated?: boolean
}) {
  // Null = no live graded metrics — show em-dash, not a misleading number
  if (score === null) {
    return big ? (
      <span className="mono" style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 4 }}>
        <span style={{ fontSize: "3.6rem", fontWeight: 700, color: "var(--muted-foreground)", lineHeight: 1 }}>—</span>
        <span style={{ fontSize: "var(--text-caption)", color: "var(--muted-foreground)" }}>no graded metrics</span>
      </span>
    ) : (
      <span className="mono" title="No graded metrics in this view"
        style={{ fontSize: "2.4rem", fontWeight: 700, color: "var(--muted-foreground)", lineHeight: 1 }}>—</span>
    )
  }

  const coverageLabel = graded !== undefined && total !== undefined
    ? `${graded}/${total} metrics` : undefined

  const isUncalibrated = calibrated === false
  const displayStyle = isUncalibrated
    ? { color: "var(--muted-foreground)", fontStyle: "italic" as const }
    : { color: gradeColor(grade, color) }

  // Only frame the value as a 0–100 score when it actually is one — a grade letter
  // or a raw numeric score. Hero values arrive pre-formatted as strings (hours, $,
  // counts), and calling those "Score: 6/100" is wrong (the arts hero read "6 out of
  // 100"). For those, show no score tooltip; the card's own hero.desc explains the value.
  const isScore = grade != null || typeof score === "number"
  const tooltipText = isUncalibrated
    ? "Estimate from an assumed value, until enough real samples are recorded"
    : isScore ? `Score: ${score}/100` : undefined

  if (big) {
    return (
      <span className="mono" style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 3 }}>
        <span title={tooltipText} style={{ display: "inline-flex", alignItems: "baseline", gap: 10, cursor: "default" }}>
          <span style={{ fontSize: "3.6rem", fontWeight: 700, lineHeight: 1, ...displayStyle }}>
            {grade || score}{isUncalibrated && "*"}
          </span>
          {!grade && typeof score === 'number' && (
            <span style={{ fontSize: "1rem", color: "var(--muted-foreground)", alignSelf: "center" }}>
              /100
            </span>
          )}
        </span>
        {coverageLabel && (
          <span style={{ fontSize: "var(--text-caption)", color: "var(--muted-foreground)" }}>{coverageLabel} graded</span>
        )}
      </span>
    )
  }

  // Compact (overview cards) — grade letter + tooltip with full score + coverage
  const compactStyle = isUncalibrated
    ? { color: "var(--muted-foreground)", fontStyle: "italic" as const }
    : { color: gradeColor(grade, color) }
  const compactTooltip = isUncalibrated
    ? "Estimate from an assumed value, until enough real samples are recorded"
    : isScore ? `Score: ${score}/100${coverageLabel ? ` · ${coverageLabel}` : ""}` : undefined

  return (
    <span className="mono" title={compactTooltip} style={{ display: "inline-flex", alignItems: "baseline", gap: 3, cursor: "default" }}>
      <span style={{ fontSize: "2.4rem", fontWeight: 700, lineHeight: 1, ...compactStyle }}>
        {grade ?? score}{isUncalibrated && "*"}
      </span>
      {!grade && typeof score === 'number' && (
        <span style={{ fontSize: "var(--text-body)", color: "var(--muted-foreground)" }}>
          /100
        </span>
      )}
    </span>
  )
}

const TIER_STYLE: Record<string, { color: string; bg: string }> = {
  PASS:     { color: "var(--good)", bg: "var(--good-bg)" },
  HIGH:     { color: "var(--bow)", bg: "var(--warn-bg)" },
  CRITICAL: { color: "var(--critical)", bg: "var(--bad-bg)" },
}

/** Pillar STATUS chip — worst metric tier + passing fraction. This is the pillar's
 *  only rollup.
 *  Worst tier wins: one CRITICAL metric marks the pillar CRITICAL — no averaging. */
export function PillarStatus({ rollup }: {
  rollup?: { worst: "PASS" | "HIGH" | "CRITICAL"; passing: number; graded: number }
}) {
  if (!rollup) return null
  const t = TIER_STYLE[rollup.worst]
  return (
    <span className="mono" style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
      <span title={`Worst metric tier in this pillar — ${rollup.passing} of ${rollup.graded} graded metrics passing`}
        style={{ display: "inline-flex", alignItems: "center", gap: 6, padding: "3px 9px", borderRadius: "var(--corner-s)",
          background: t.bg, border: `1px solid ${tint(t.color, 27)}`, cursor: "default" }}>
        <span style={{ width: 7, height: 7, borderRadius: "50%", background: t.color, flexShrink: 0 }} />
        <span style={{ fontSize: "var(--text-caption)", fontWeight: 700, letterSpacing: 1, color: t.color }}>{rollup.worst}</span>
        <span style={{ fontSize: "var(--text-caption)", color: "var(--muted-foreground)" }}>{rollup.passing}/{rollup.graded}</span>
      </span>
    </span>
  )
}

/** Trend arrow + numeric delta for a pillar score.
 *  null  → no prior baseline, renders nothing.
 *  0     → baseline exists, score held steady, renders "—".
 *  nonzero → renders colored arrow + value. */
export function ScoreDelta({ delta, big, lowerIsBetter }: { delta?: number | null; big?: boolean; lowerIsBetter?: boolean }) {
  if (delta == null) return null
  if (delta === 0) return (
    <span className="mono" style={{
      fontSize: big ? "1rem" : "var(--text-caption)",
      color: "var(--muted-foreground)",
      marginLeft: big ? 12 : 6,
    }}>—</span>
  )
  const up = delta > 0
  const arrow = up ? "▲" : "▼"
  // Arrow follows the numeric change; colour follows whether that change is good.
  const good = lowerIsBetter ? !up : up
  const color = good ? "var(--good)" : "var(--sword)"
  const sign = up ? "+" : ""
  return (
    <span className="mono" style={{
      display: "inline-flex", alignItems: "center", gap: 3,
      fontSize: big ? "1rem" : "var(--text-caption)", color,
      marginLeft: big ? 12 : 6,
    }}>
      <span style={{ fontSize: big ? "0.9rem" : "var(--text-caption)" }}>{arrow}</span>
      <span>{sign}{delta}</span>
    </span>
  )
}

export function TierMixMini({ mix, selectedTier, onSelect }: {
  mix: TierMix
  selectedTier?: string | null
  onSelect?: (tier: string | null) => void
}) {
  if (!mix?.slices) return null
  const slices = parseMix(mix.slices).filter((s) => s.value > 0)
  if (!slices.length) return null
  // The ring and tier percentages stay on the card; the model names,
  // backing source and attribution note moved into tooltips instead of loose text.
  const Row = onSelect ? "button" : "div"
  const toggle = onSelect && ((tier: string) => onSelect(selectedTier === tier ? null : tier))
  const source = [`by ${mix.backing}`, mix.attribution,
    mix.excluded_empty_records ? `${mix.excluded_empty_records.toLocaleString()} empty records excluded` : null]
    .filter(Boolean).join(" · ")
  return (
    <div data-testid="tier-mix">
      <div className="mono tip-wide" data-tip={source} tabIndex={0} aria-description={source}
        style={{ fontSize: "var(--text-caption)", color: "var(--muted-foreground)", marginBottom: 6, cursor: "help" }}>
        TOKEN SPEND BY MODEL TIER
        {selectedTier && (
          <span style={{ marginLeft: 6, color: "var(--foreground)" }}>· {selectedTier} filtered</span>
        )}
      </div>
      <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
        <PieChart data={slices} size={76} innerRadius={22} padAngle={0.03} cornerRadius={3} onSelect={toggle} />
        <div style={{ display: "grid", gridTemplateColumns: slices.length > 3 ? "auto auto" : "auto", gap: "2px 6px" }}>
          {slices.map((s) => {
            const active = selectedTier === s.label
            const models = mix.models?.[s.label] ?? TIER_MODEL_LABELS[s.label] ?? ""
            const action = onSelect ? (active ? `Clear ${s.label} tier filter` : `Filter metrics to ${s.label} model tier only`) : ""
            const tip = [models, action].filter(Boolean).join(" · ")
            return (
              <Row
                key={s.label}
                className="mono tip-wide"
                data-tip={tip || undefined}
                {...(onSelect ? { type: "button" as const, "aria-pressed": active, onClick: () => toggle?.(s.label) } : { tabIndex: tip ? 0 : undefined })}
                style={{ display: "flex", alignItems: "center", gap: 6, padding: "3px 6px", borderRadius: "var(--corner-s)", textAlign: "left",
                  cursor: onSelect ? "pointer" : "default", border: `1px solid ${active ? s.color : "transparent"}`,
                  background: active ? "var(--surface-2)" : "none",
                  fontSize: "var(--text-caption)", color: "var(--text-soft)", fontWeight: 700, whiteSpace: "nowrap" }}
              >
                <span aria-hidden style={{ width: 8, height: 8, borderRadius: 2, background: s.color, flexShrink: 0 }} />
                {s.label} {s.value.toFixed(0)}%
              </Row>
            )
          })}
        </div>
      </div>
    </div>
  )
}

/** Trend line over a recent history, scaled to its own range. */
export function Sparkline({ history, color }: { history: number[]; color: string }) {
  const W = 200, H = 48, PAD = 6
  const min = Math.min(...history), range = Math.max(...history) - min
  const points = history.map((v, i) => [
    PAD + ((W - 2 * PAD) * i) / Math.max(1, history.length - 1),
    H - PAD - (H - 2 * PAD) * (range ? (v - min) / range : 0.5), // a flat history sits mid-height
  ])
  const line = points.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join("L")
  const [lastX, lastY] = points[points.length - 1]
  return (
    <svg width={W} height={H} role="img" aria-label={`Trend over ${history.length} snapshots`}>
      <path d={`M${line}L${lastX},${H}L${PAD},${H}Z`} fill={color} fillOpacity={0.14} />
      <path d={`M${line}`} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={lastX} cy={lastY} r={3} fill={color} />
    </svg>
  )
}

// SLO status badge — color + a distinct shape (glyph), never color alone (colorblind-safe).
// INFO = informational/no-target (neutral, NOT green — untargeted ≠ passing).
import type { SloStatus } from "@/lib/slo"
const SLO_STYLE: Record<SloStatus, { color: string; glyph: string; label: string }> = {
  OK:     { color: "var(--good)",                 glyph: "✓", label: "OK" },
  WARN:   { color: "var(--bow)",              glyph: "▲", label: "WARN" },
  FAIL:   { color: "var(--sword)",            glyph: "✕", label: "FAIL" },
  "needs:human": { color: "var(--warn)",          glyph: "🔧", label: "NEEDS HUMAN" },
  INFO:   { color: "var(--muted-foreground)", glyph: "○", label: "NO TARGET" },
  NODATA: { color: "var(--muted-foreground)", glyph: "—", label: "NO DATA" },
}

export function StatusBadge({ status, title }: { status: SloStatus; title?: string }) {
  const s = SLO_STYLE[status]
  return (
    <span className="mono" title={title ?? s.label}
      style={{ display: "inline-flex", alignItems: "center", gap: 4, padding: "1px 6px", borderRadius: "var(--corner-s)",
        background: tint(s.color, 8), border: `1px solid ${tint(s.color, 25)}`, cursor: "default", whiteSpace: "nowrap" }}>
      <span aria-hidden style={{ color: s.color, fontSize: "var(--text-caption)", fontWeight: 700, lineHeight: 1 }}>{s.glyph}</span>
      <span style={{ fontSize: "var(--text-caption)", fontWeight: 700, letterSpacing: 0.6, color: s.color }}>{s.label}</span>
    </span>
  )
}
