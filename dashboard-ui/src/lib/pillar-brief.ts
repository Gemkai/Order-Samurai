// What one pillar's readings come to, in a sentence (Overview row) and a short paragraph (pillar page).
// Every word comes from the readings: nothing here guesses at a cause.
import type { PillarKey } from "@/types"
import { metricLabel, type FlatMetric } from "./data"
import { formatNumber, formatReading } from "./metric-detail"
import { rollupMetrics } from "./metric-policy"
import { num } from "./metrics"

export interface PillarBrief {
  /** One sentence: the point. */
  bluf: string
  /** The other metrics at the lead's tier, and how many more only warn. */
  also: string | null
}

type Tier = "fail" | "warn"
const NAMED = 2

/** How far a metric is past its own line, or null when that cannot be measured. */
function overshoot({ env }: FlatMetric, tier: Tier): { excess: number; share: number } | null {
  const rule = env.rule
  if (!rule || rule.per || env.status === "needs:human") return null
  const line = rule[tier]
  const excess = rule.dir === "lower" ? num(env.val) - line : line - num(env.val)
  return excess < 0 ? null : { excess, share: excess / Math.max(Math.abs(line), 1) }
}

const furthestFirst = (metrics: FlatMetric[], tier: Tier) => {
  const share = (m: FlatMetric) => overshoot(m, tier)?.share ?? -1
  return [...metrics].sort((a, b) => share(b) - share(a))
}

function distance({ env }: FlatMetric, tier: Tier, excess: number): string {
  const amount = formatNumber(excess)
  if (amount === "0") return `right at the ${tier} line`
  const unit = env.is_percent ? (amount === "1" ? " point" : " points") : ""
  return `${amount}${unit} ${env.rule?.dir === "higher" ? "under" : "over"} the ${tier} line`
}

function leadSentence(lead: FlatMetric, tier: Tier, alone: boolean): string {
  const label = metricLabel(lead.key), value = formatReading(lead.env)
  const past = overshoot(lead, tier)
  const at = past ? `at ${value}, ${distance(lead, tier, past.excess)}`
    : `at ${value}${lead.env.rule?.per ? ` (graded per ${lead.env.rule.per})` : ""}`
  if (tier === "warn") return `Nothing is failing; watch ${label} ${at}.`
  if (!past) return `${label} needs attention ${at}.`
  return alone ? `${label} is the one failure ${at}.` : `${label} is furthest past its limit ${at}.`
}

function listed(names: string[]): string {
  if (names.length <= NAMED) return names.join(" and ")
  return `${names.slice(0, NAMED).join(", ")}, and ${names.length - NAMED} more`
}

export function pillarBrief(metrics: FlatMetric[], pk: PillarKey): PillarBrief {
  const graded = rollupMetrics(metrics, pk)
  const failing = graded.filter(({ env }) => env.status === "FAIL" || env.status === "needs:human")
  const warning = graded.filter(({ env }) => env.status === "WARN")
  if (graded.length === 0) return { bluf: "Nothing here is graded yet.", also: null }
  if (failing.length + warning.length === 0) {
    return { bluf: graded.length === 1 ? "The one graded metric is passing." : `All ${graded.length} graded metrics are passing.`, also: null }
  }
  const tier: Tier = failing.length ? "fail" : "warn"
  const [lead, ...others] = furthestFirst(failing.length ? failing : warning, tier)
  const also = [
    others.length > 0 && `Also ${tier === "fail" ? "failing" : "on warning"}: ${listed(others.map((m) => metricLabel(m.key)))}.`,
    tier === "fail" && warning.length > 0 && `${warning.length} more on warning.`,
  ].filter(Boolean).join(" ")
  return { bluf: leadSentence(lead, tier, others.length === 0), also: also || null }
}
