// Pure widget selection for pillar metric cards: the widget follows the metric's
// shape (reading, target, ratio, trend, parts) rather than its name.
import type { FlatMetric } from "@/lib/data"
import { metricReading } from "@/lib/metric-policy"
import { num } from "@/lib/metrics"

export type WidgetKind = "none" | "clear" | "split" | "arc" | "meter" | "pills" | "stat"

export function widgetKind(m: FlatMetric): WidgetKind {
  const env = m.env
  if (!metricReading(env)) return "none"
  const rule = env.rule
  // "All clear" only when the server's grading agrees (OK or ungraded status).
  if (rule?.dir === "lower" && num(env.val) === 0 && (!env.status || env.status === "OK")) return "clear"
  const counted = (env.mitigation_levers ?? []).filter((l) => typeof l.count === "number" && l.count > 0)
  if (counted.length >= 2) return "split"
  if (env.is_percent) return "arc"
  // A per-unit rule (e.g. per session) grades a normalized rate, not the raw total,
  // so the raw value cannot be drawn against its thresholds.
  if (rule && !rule.per) return "meter"
  if ((env.history ?? []).filter((x) => Number.isFinite(x)).length >= 2) return "pills"
  return "stat"
}

/** One scale holding the value and both thresholds, with 15% headroom. */
export function meterScale(value: number, rule: { dir: "lower" | "higher"; warn: number; fail: number }):
  { max: number; fill: number; warn: number; fail: number } {
  const top = Math.max(value, rule.warn, rule.fail, 0)
  const max = top > 0 ? top * 1.15 : 1
  const frac = (x: number) => Math.max(0, Math.min(1, x / max))
  return { max, fill: frac(value), warn: frac(rule.warn), fail: frac(rule.fail) }
}
