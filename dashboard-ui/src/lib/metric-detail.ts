// Pure helpers behind the pillar metric cards and the metric dialog: where a detail-only
// reading belongs, how cards are ordered, and how a reading is put into words.
import type { MetricEnvelope, PillarKey, Pillars } from "@/types"
import { flatten, type FlatMetric } from "./data"
import { metricPolicy, metricReading, retiredMetric, visibleMetrics } from "./metric-policy"
import { num } from "./metrics"
import { metricStatus, needsAttention } from "./slo"

/** The pillar's current metrics: visible, not retired. */
export function activeMetrics(pillars: Pillars, pk: PillarKey): FlatMetric[] {
  return visibleMetrics(flatten(pillars, pk), pk).filter((m) => !retiredMetric(pk, m.key))
}

/** A merged metric goes under the card its `merge_into` names, else under
 *  the first card of its family; with neither, it is a card itself, so no reading is lost. */
export function attachDetails(items: FlatMetric[], pk: PillarKey): { cards: FlatMetric[]; related: Map<string, FlatMetric[]> } {
  const merged = (m: FlatMetric) => metricPolicy(pk, m.key)?.decision === "merge"
  const own = items.filter((m) => !merged(m))
  const family = (key: string) => metricPolicy(pk, key)?.family
  const parentOf = (m: FlatMetric) => {
    const target = metricPolicy(pk, m.key)?.merge_into?.split(".").pop()
    return own.find((c) => c.key === target) ?? own.find((c) => family(c.key) != null && family(c.key) === family(m.key))
  }
  const related = new Map<string, FlatMetric[]>()
  const cards = items.filter((m) => {
    const parent = merged(m) ? parentOf(m) : undefined
    if (!parent) return true
    related.set(parent.key, [...(related.get(parent.key) ?? []), m])
    return false
  })
  return { cards, related }
}

export type CardState = "attention" | "ok" | "untargeted" | "unavailable"

export function cardState(env: MetricEnvelope): CardState {
  if (!metricReading(env)) return "unavailable"
  if (needsAttention(env)) return "attention"
  return metricStatus(env) === "OK" ? "ok" : "untargeted"
}

/** Most urgent first; ties keep payload order. */
export function bySeverity(cards: FlatMetric[]): FlatMetric[] {
  const rank = ({ env }: FlatMetric) => {
    const state = cardState(env)
    if (state === "attention") return env.status === "WARN" ? 1 : 0
    return { ok: 2, untargeted: 3, unavailable: 4 }[state]
  }
  return [...cards].sort((a, b) => rank(a) - rank(b))
}

export const formatNumber = (n: number): string => n.toLocaleString("en-US", { maximumFractionDigits: 2 })

export function formatReading(env: MetricEnvelope): string {
  const val = String(env.val ?? "")
  if (!/^[+-]?\d+(?:\.\d+)?$/.test(val)) return val
  return `${formatNumber(Number(val))}${env.is_percent ? "%" : ""}`
}

/** Zero on a lower-is-better metric that the server does not grade otherwise. */
const allClear = (env: MetricEnvelope) => env.rule?.dir === "lower" && num(env.val) === 0 && (!env.status || env.status === "OK")

/** Distance to the nearest threshold, or null when the value cannot be compared with one:
 *  no reading, no rule, or a rule on a per-unit rate rather than on the value shown. */
export function thresholdDistance(env: MetricEnvelope): string | null {
  const rule = env.rule
  if (!metricReading(env) || !rule || rule.per) return null
  const value = num(env.val)
  if (allClear(env)) return "All clear"
  const [name, line] = Math.abs(value - rule.fail) <= Math.abs(value - rule.warn)
    ? ["fail", rule.fail] as const : ["warn", rule.warn] as const
  if (value === line) return `At the ${name} line`
  const side = rule.dir === "lower" ? (value > line ? "over" : "below") : (value > line ? "above" : "under")
  return `${formatNumber(Math.abs(value - line))}${env.is_percent ? " points" : ""} ${side} the ${name} line`
}

/** One plain sentence: how bad is it? */
export function verdict(env: MetricEnvelope): string {
  if (!metricReading(env)) return "There is no current reading, so this cannot be judged."
  const rule = env.rule
  if (!rule) return "It has no target, so it is for information only and raises no alert."
  const unit = env.is_percent ? "%" : ""
  const lines = `warns at ${formatNumber(rule.warn)}${unit} and fails at ${formatNumber(rule.fail)}${unit}`
  if (rule.per) return `Graded per ${rule.per}, not on this total: it ${lines} per ${rule.per}.`
  if (allClear(env) && rule.warn === 0) return `All clear. Anything above 0 warns, and it fails at ${formatNumber(rule.fail)}${unit}.`
  return `${thresholdDistance(env)}. It ${lines}; ${rule.dir} is better.`
}

export interface DetailParts { items: { name: string; facts: string }[]; facts: string[]; notes: string[] }

/** Longest detail still read as a single fact. */
const SHORT_DETAIL = 120

/** Sort a producer's detail text into named findings, counted facts and method notes. */
export function splitDetail(detail?: string): DetailParts {
  const out: DetailParts = { items: [], facts: [], notes: [] }
  // The page header already shows the window.
  const text = (detail ?? "").trim().replace(/^Window \[[^\])]*[\])]\.\s*/, "")
  if (!text) return out
  if (text.length <= SHORT_DETAIL) return { ...out, facts: [text] }
  for (const sentence of text.split(/(?<=\.)\s+/)) {
    const entries = sentence.split("; ").map((part) => /^([^\s:][^:]*): (.+)$/s.exec(part))
    const singleCount = entries.length === 1 && /^\d+(?:\.\d+)? (?:of \d+|hours?\b)/.test(entries[0]?.[2] ?? "")
    if ((entries.length >= 2 || singleCount) && entries.every((e) => e !== null)) {
      out.items.push(...entries.map((e) => ({ name: e[1], facts: e[2].replace(/\.$/, "") })))
    } else (/^\d/.test(sentence) ? out.facts : out.notes).push(sentence)
  }
  return out
}
