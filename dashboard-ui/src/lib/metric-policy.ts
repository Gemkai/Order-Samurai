// Which metrics the dashboard reports, which it folds into another one, and which it has retired.
import disposition from "../../../metric_disposition.json"
import type { CategoryScore, MetricEnvelope, PillarKey } from "@/types"
import type { FlatMetric } from "./data"

export interface MetricPolicy {
  id: string
  metric: string
  pillar: string
  decision: "keep" | "merge" | "retire"
  family: string
  destination: string
  runtime_pillar: PillarKey | null
  surface: string
  show_data_gap?: boolean
  note: string
  /** Merged metrics: id of the metric this one is a detail of. */
  merge_into?: string
}

export const METRIC_POLICY = disposition.metrics as MetricPolicy[]
const policies = new Map(METRIC_POLICY.filter((p) => p.runtime_pillar)
  .map((p) => [`${p.runtime_pillar}.${p.metric}`, p]))

export function metricPolicy(pk: PillarKey, key: string): MetricPolicy | undefined {
  return policies.get(`${pk}.${key}`)
}

export function retiredMetric(pk: PillarKey, key: string): boolean {
  return metricPolicy(pk, key)?.decision === "retire"
}

/** Merged metrics stay visible as detail but, like retired ones, never feed a pillar rollup */
export function rollupExcluded(pk: PillarKey, key: string): boolean {
  const d = metricPolicy(pk, key)?.decision
  return d === "retire" || d === "merge"
}

export function metricReading(env: MetricEnvelope | undefined): boolean {
  if (!env || env.is_simulated || env.data_gap) return false
  const value = String(env.val ?? "").trim().replace(/[,%$]/g, "")
  return value !== "" && Number.isFinite(Number(value))
}

export function visibleMetrics(metrics: FlatMetric[], pk: PillarKey): FlatMetric[] {
  return metrics.filter(({ key, env }) => !env.is_simulated || retiredMetric(pk, key)
    || (env.data_gap === true && metricPolicy(pk, key)?.show_data_gap === true))
}

/** The metrics a pillar's status is rolled up from: graded, readable, and neither retired nor merged into another. */
export function rollupMetrics(metrics: FlatMetric[], pk: PillarKey): FlatMetric[] {
  return metrics.filter(({ key, env }) => !retiredMetric(pk, key) && metricReading(env)
    && env.status != null && (env.is_graded || env.rule) && !rollupExcluded(pk, key))
}

/** Project only the presentation. Raw envelopes and control status remain untouched. */
export function displayScore(metrics: FlatMetric[], pk: PillarKey, raw?: CategoryScore): CategoryScore {
  const active = metrics.filter((m) => !retiredMetric(pk, m.key))
  const known = active.filter((m) => metricReading(m.env))
  // A merged metric still counts as measured (coverage), but never feeds the rollup.
  const measured = known.filter((m) => m.env.status != null && (m.env.is_graded || m.env.rule))
  const graded = rollupMetrics(metrics, pk)
  const eligible = active.filter((m) => m.env.is_graded || m.env.rule || m.env.status).length
  const fail = graded.some((m) => m.env.status === "FAIL" || m.env.status === "needs:human")
  const warn = graded.some((m) => m.env.status === "WARN")
  // A missing effective rule on an unavailable metric makes its eligibility unknown.
  const unknownEligibility = active.some((m) => !metricReading(m.env) && !m.env.rule && m.env.is_graded == null)
  return {
    graded_count: graded.length,
    total_gradeable: unknownEligibility ? undefined : eligible,
    coverage_pct: !unknownEligibility && eligible > 0 ? Math.round(1000 * measured.length / eligible) / 10 : null,
    flags: (raw?.flags ?? []).filter((f) => known.some((m) => m.key === f.name)),
    rollup: graded.length ? {
      worst: fail ? "CRITICAL" : warn ? "HIGH" : "PASS",
      passing: graded.filter((m) => m.env.status === "OK").length,
      graded: graded.length,
    } : undefined,
  }
}

/** Reflexes and needs-attention items leave out a metric the dashboard no longer reports by itself. */
export function reportedMetric(pk: string, key: string): boolean {
  return !rollupExcluded(pk as PillarKey, key)
}
