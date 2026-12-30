// Pure metric helpers (testable, no React).
import type { PillarKey, WIDPayload, Pillars, PillarMeta, Group, MetricEnvelope, Reflex } from "@/types"
import { flatten, metricLabel, type FlatMetric } from "@/lib/data"
import { metricReading, reportedMetric, retiredMetric } from "./metric-policy"

export const num = (s: string): number => {
  const n = parseFloat(String(s).replace(/[^0-9.-]/g, ""))
  return Number.isFinite(n) ? n : 0
}

export interface HeroResolved {
  /** Key of the metric holding the slot, headline or fallback. */
  key: string | undefined
  label: string
  desc: string
  val: string | null
  calibrated: boolean
  delta: number | null
  fallbackActive: boolean
  /** Live component breakdown for composite heroes (env.detail), when present. */
  detail?: string
  /** Permanent honest "est." badge — estimate BY DESIGN (real counts x asserted
   *  coefficients, no sample source), distinct from "interim/awaiting calibration". */
  estimate?: boolean
  /** Direction of the envelope that won the slot (its own grading rule); undefined when
   *  ungraded, so callers choose a fallback. */
  lowerIsBetter?: boolean
}

function hasReading(env: MetricEnvelope | undefined): env is MetricEnvelope {
  return metricReading(env)
}

/** Resolve a pillar's hero metric with calibration gating: the headline estimate
 *  holds the slot only when calibrated; until then the real measured fallback is
 *  shown. Keeps modeled numbers off the most prominent dashboard position. */
export function resolveHero(groups: Record<string, Group> | undefined, meta: PillarMeta): HeroResolved {
  const find = (key: string) => {
    for (const g of Object.values(groups ?? {})) if (g[key]) return g[key]
    return undefined
  }
  // Compact display string — always a string so ScoreNumber never appends "/100".
  const fmt = (raw: string): string => {
    const n = parseFloat(String(raw).replace(/[^0-9.-]/g, ""))
    if (!Number.isFinite(n)) return String(raw)
    if (Math.abs(n) >= 10000) return `${Math.round(n / 1000)}k`
    if (Math.abs(n) >= 100) return String(Math.round(n))
    return String(+n.toFixed(Math.abs(n) >= 10 ? 1 : 2))
  }
  let env = meta.headline ? find(meta.headline) : undefined
  let key = meta.headline
  let label = meta.headlineLabel ?? meta.headline ?? ""
  let desc = meta.headlineDesc ?? ""
  let fallbackActive = false
  // Fall back when the headline has no reading or still waits for calibration. An estimate by
  // design will never be calibrated, so it keeps the slot and wears its estimate mark.
  const untrustworthy =
    (env?.calibrated === false && env?.estimate_by_design !== true) ||
    !hasReading(env)
  if (untrustworthy && meta.fallback) {
    const fb = find(meta.fallback.key)
    if (hasReading(fb)) { env = fb; key = meta.fallback.key; label = meta.fallback.label; desc = meta.fallback.desc; fallbackActive = true }
  }

  // Missing or simulated readings show no value or delta.
  if (!hasReading(env)) return { key, label, desc, val: null, calibrated: true, delta: null, fallbackActive }
  const d = parseFloat(env.delta)
  return {
    key, label, desc, val: fmt(env.val),
    calibrated: env.calibrated !== false,
    delta: isNaN(d) ? null : d,
    fallbackActive,
    detail: env.detail,
    estimate: env.estimate_by_design === true || env.calibrated === false || key === "Total_Cost",
    lowerIsBetter: env.rule ? env.rule.dir === "lower" : key === "Total_Cost" ? true : undefined,
  }
}

/** A trend arrow or delta needs enough history to mean anything; one or two points is noise. */
export const MIN_TREND_POINTS = 3
export function hasTrend(env: { history?: number[] | null }): boolean {
  return (env.history ?? []).filter((x) => Number.isFinite(x)).length >= MIN_TREND_POINTS
}

// top trending metrics in a pillar (live, |delta|>0), biggest movers first
export function topMovers(pillars: Pillars, pk: PillarKey, n = 3): FlatMetric[] {
  return flatten(pillars, pk)
    .filter((m) => !retiredMetric(pk, m.key) && metricReading(m.env) && hasTrend(m.env) && m.env.delta && num(m.env.delta) !== 0)
    .sort((a, b) => Math.abs(num(b.env.delta)) - Math.abs(num(a.env.delta)))
    .slice(0, n)
}

// find the FlatMetric a metric-reflex points at (id = "metric:<pk>:<Metric_Name>")
export function reflexMetric(payload: WIDPayload, r: Reflex): { metric: FlatMetric; color: string } | null {
  const parts = r.id.split(":")
  if (parts[0] !== "metric") return null
  const pk = parts[1] as PillarKey
  const key = parts.slice(2).join(":")
  const m = flatten(payload.pillars, pk).find((x) => x.key === key)
  return m ? { metric: m, color: `var(--${pk})` } : null
}

export type ScoreScope = "window" | "all"
export const scoreMap = (p: WIDPayload, scope: ScoreScope) =>
  scope === "all" ? p.category_scores_lifetime : p.category_scores

/** True only when the aggregator reported a Pro entitlement; anything else stays locked. */
export const isProEntitled = (payload: WIDPayload): boolean => payload.license?.tier === "pro"

/** Free is the whole Security pillar. The other pillars are Pro. */
export const FREE_PILLARS: ReadonlySet<PillarKey> = new Set<PillarKey>(["sword"])
export const isPillarUnlocked = (payload: WIDPayload, pk: PillarKey): boolean =>
  FREE_PILLARS.has(pk) || isProEntitled(payload)

/** A reflex belongs to a pillar only when its id is metric:<pillar>:<name>; system reflexes stay visible to all. */
export const isReflexUnlocked = (payload: WIDPayload, reflexId: string): boolean => {
  const pk = /^metric:(bow|sword|brush|arts):/.exec(reflexId)?.[1] as PillarKey | undefined
  return !pk || isPillarUnlocked(payload, pk)
}

/** A reflex names its metric by key ("Doc Parity Issues"). Say the name the rest of the screen uses. */
const withLabel = (r: Reflex, key?: string): Reflex => {
  const raw = key?.replaceAll("_", " ")
  return key && raw && r.message.startsWith(`${raw} `) ? { ...r, message: metricLabel(key) + r.message.slice(raw.length) } : r
}

/** The reflexes to show: those this tier can open, on metrics the dashboard reports. */
export const visibleReflexes = (payload: WIDPayload): Reflex[] =>
  [...(payload.reflexes ?? []), ...(payload.advisory_reflexes ?? []).map((r) => ({ ...r, auto_remediable: false }))].flatMap((r) => {
    const m = /^metric:(bow|sword|brush|arts):(.+)$/.exec(r.id)
    return isReflexUnlocked(payload, r.id) && (!m || reportedMetric(m[1], m[2])) ? [withLabel(r, m?.[2])] : []
  })

/** Needs-attention counts only the pillars this tier can open and the metrics the dashboard reports. */
export const visibleAttention = (payload: WIDPayload): WIDPayload["needs_attention"] => {
  const na = payload.needs_attention
  if (!na) return na
  const items = na.items.filter((i) => isPillarUnlocked(payload, i.pillar) && reportedMetric(i.pillar, i.metric))
  return { ...na, items, count: items.length }
}
