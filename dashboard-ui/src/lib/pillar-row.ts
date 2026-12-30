import { PILLARS, type PillarKey, type WIDPayload } from "@/types"
import { flatten } from "@/lib/data"
import { isPillarUnlocked, resolveHero, visibleAttention } from "@/lib/metrics"
import { displayScore } from "@/lib/metric-policy"
import { pillarAttentionCounts } from "@/lib/pillar-attention"
import { pillarBrief } from "@/lib/pillar-brief"

/** Everything one compact Overview pillar row shows. Detail beyond this lives on the pillar page. */
export interface PillarRowState {
  key: PillarKey
  label: string
  category: string
  /** The pillar's own status: worst tier of its graded metrics, or UNGRADED when none are graded. No fraction. */
  chip: { kind: "ungraded" | "graded"; label: "UNGRADED" | "PASS" | "HIGH" | "CRITICAL" }
  hero: { state: "value" | "uncalibrated" | "unavailable"; text: string }
  /** Name of the metric holding the hero slot (no interim / estimate marker; those are on the pillar page). */
  heroLabel: string
  /** The pillar's point in one sentence. */
  bluf: string
  counts: { fail: number; warn: number }
  isWorst: boolean
  /** The headline is an estimate, and says so beside its name. */
  estimate: boolean
  /** Part of Pro on this install: the row names the pillar and shows no reading. */
  locked: boolean
}

const TIER_RANK = { CRITICAL: 0, HIGH: 1, PASS: 2 } as const

export function derivePillarRows(payload: WIDPayload): PillarRowState[] {
  const counts = pillarAttentionCounts({ needs_attention: visibleAttention(payload) })
  const rollups = Object.fromEntries(PILLARS.map((p) => [p.key, !isPillarUnlocked(payload, p.key) ? undefined :
    displayScore(flatten(payload.pillars, p.key), p.key, payload.category_scores[p.key]).rollup,
  ])) as Record<PillarKey, ReturnType<typeof displayScore>["rollup"]>

  // Worst pillar by tier (CRITICAL > HIGH > PASS), ties broken by lowest passing ratio; marked only when CRITICAL.
  const worstKey = [...PILLARS].sort((a, b) => {
    const ra = rollups[a.key], rb = rollups[b.key]
    const ta = ra ? TIER_RANK[ra.worst] : 2, tb = rb ? TIER_RANK[rb.worst] : 2
    if (ta !== tb) return ta - tb
    return (ra ? ra.passing / Math.max(ra.graded, 1) : 1) - (rb ? rb.passing / Math.max(rb.graded, 1) : 1)
  })[0].key
  const worstMarked = rollups[worstKey]?.worst === "CRITICAL"

  return PILLARS.map((p) => {
    const rollup = rollups[p.key]
    if (!isPillarUnlocked(payload, p.key)) return {
      key: p.key, label: p.label, category: p.category, chip: { kind: "ungraded", label: "UNGRADED" },
      hero: { state: "unavailable", text: "—" }, heroLabel: p.headlineLabel ?? "", bluf: `${p.label} metrics are part of Pro.`,
      counts: { fail: 0, warn: 0 }, isWorst: false, estimate: false, locked: true,
    }
    const hero = resolveHero(payload.pillars[p.key], p)
    return {
      key: p.key,
      label: p.label,
      category: p.category,
      chip: rollup ? { kind: "graded", label: rollup.worst } : { kind: "ungraded", label: "UNGRADED" },
      hero: hero.val === null ? { state: "unavailable", text: "—" }
        : hero.calibrated === false ? { state: "uncalibrated", text: `${hero.val}*` }
        : { state: "value", text: hero.val },
      heroLabel: hero.label,
      bluf: pillarBrief(flatten(payload.pillars, p.key), p.key).bluf,
      counts: { ...counts[p.key] },
      isWorst: worstMarked && p.key === worstKey,
      estimate: hero.val !== null && !!hero.estimate,
      locked: false,
    }
  })
}
