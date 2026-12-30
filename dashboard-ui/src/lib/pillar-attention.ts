import type { NeedsAttention, PillarKey } from "@/types"

type AttentionPillar = PillarKey
export type PillarAttentionCounts = Record<AttentionPillar, { fail: number; warn: number }>

const PILLAR_KEYS: readonly AttentionPillar[] = ["bow", "sword", "brush", "arts"]
const isPillar = (p: unknown): p is AttentionPillar => typeof p === "string" && (PILLAR_KEYS as readonly string[]).includes(p)

/** Breaching metrics per pillar, from the listed items (not `count`). A metric counts once per pillar;
 *  listed as both WARN and FAIL it counts as a fail. needs:human items and unknown pillars are ignored. */
export function pillarAttentionCounts(payload: { needs_attention?: NeedsAttention }): PillarAttentionCounts {
  const worst = new Map<string, "fail" | "warn">()
  for (const item of payload.needs_attention?.items ?? []) {
    if (!isPillar(item.pillar)) continue
    const level = item.status === "FAIL" ? "fail" : item.status === "WARN" ? "warn" : null
    if (!level) continue
    const key = `${item.pillar}\u0000${item.metric}`
    if (worst.get(key) !== "fail") worst.set(key, level)
  }
  const out = Object.fromEntries(PILLAR_KEYS.map((k) => [k, { fail: 0, warn: 0 }])) as PillarAttentionCounts
  for (const [key, level] of worst) out[key.slice(0, key.indexOf("\u0000")) as AttentionPillar][level] += 1
  return out
}
