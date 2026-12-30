import { describe, it, expect } from "vitest"
import { num, scoreMap, topMovers, reflexMetric, resolveHero, isProEntitled, visibleAttention, visibleReflexes } from "./metrics"
import type { FlatMetric } from "@/lib/data"
import type { WIDPayload, Pillars, Reflex } from "@/types"

const fm = (key: string, env: Partial<FlatMetric["env"]> = {}): FlatMetric => ({
  group: "G", key,
  env: { val: "0", delta: "0", trend: "neutral", history: [], is_percent: false,
         is_count: false, is_simulated: false, tier: "DERIVED", timestamp: "", ...env },
})

describe("num", () => {
  it("parses messy strings", () => {
    expect(num("1,234")).toBe(1234)
    expect(num("18.97")).toBeCloseTo(18.97)
    expect(num("-")).toBe(0)
  })
})

describe("scoreMap", () => {
  it("picks window vs lifetime", () => {
    const w = { worst: "PASS", passing: 1, graded: 1 }
    const l = { worst: "HIGH", passing: 2, graded: 3 }
    const p = { category_scores: { bow: { rollup: w } }, category_scores_lifetime: { bow: { rollup: l } } } as unknown as WIDPayload
    expect(scoreMap(p, "window").bow.rollup).toEqual(w)
    expect(scoreMap(p, "all").bow.rollup).toEqual(l)
  })
})

const emptyPillars = (): Pillars => ({ bow: {}, sword: {}, brush: {}, arts: {} })

describe("topMovers", () => {
  it("returns reported metrics with a real trend, biggest move first", () => {
    const h = { history: [1, 2, 3] }
    const pillars: Pillars = {
      bow: { G: {
        Error_Rate: { ...fm("Error_Rate").env, ...h, delta: "+50", val: "50" }, // retired
        Mechanism_Orphans: { ...fm("Mechanism_Orphans").env, ...h, delta: "+1", val: "1" },
        Stale_Branch_Count: { ...fm("Stale_Branch_Count").env, ...h, delta: "-8", val: "8" },
        MCP_Smoke_Fails: { ...fm("MCP_Smoke_Fails").env, history: [1, 9], delta: "+8", val: "9" }, // two points
      }},
      sword: {}, brush: {}, arts: {},
    }
    expect(topMovers(pillars, "bow").map((m) => m.key)).toEqual(["Stale_Branch_Count", "Mechanism_Orphans"])
  })

  it("excludes simulated metrics", () => {
    const pillars: Pillars = {
      bow: { G: {
        Error_Rate: { ...fm("Error_Rate").env, delta: "+99", val: "99", is_simulated: true },
      }},
      sword: {}, brush: {}, arts: {},
    }
    expect(topMovers(pillars, "bow")).toHaveLength(0)
  })

  it("excludes metrics with zero delta", () => {
    const pillars: Pillars = {
      bow: { G: { Error_Rate: { ...fm("Error_Rate").env, delta: "0", val: "5" } } },
      sword: {}, brush: {}, arts: {},
    }
    expect(topMovers(pillars, "bow")).toHaveLength(0)
  })
})

describe("reflexMetric", () => {
  it("returns metric and pillar color for a valid metric reflex", () => {
    const pillars: Pillars = {
      bow: { G: { Error_Rate: { ...fm("Error_Rate").env, val: "2" } } },
      sword: {}, brush: {}, arts: {},
    }
    const payload = { pillars } as unknown as WIDPayload
    const reflex = { id: "metric:bow:Error_Rate" } as Reflex
    const result = reflexMetric(payload, reflex)
    expect(result).not.toBeNull()
    expect(result!.metric.key).toBe("Error_Rate")
    expect(result!.color).toBe("var(--bow)")
  })

  it("returns null for non-metric reflex ids", () => {
    const payload = { pillars: emptyPillars() } as unknown as WIDPayload
    const reflex = { id: "nudge:some:nudge" } as Reflex
    expect(reflexMetric(payload, reflex)).toBeNull()
  })

  it("returns null when metric key not found in pillar", () => {
    const payload = { pillars: emptyPillars() } as unknown as WIDPayload
    const reflex = { id: "metric:bow:Nonexistent" } as Reflex
    expect(reflexMetric(payload, reflex)).toBeNull()
  })
})

describe("resolveHero data-gap gating", () => {
  const meta = {
    headline: "Estimated_Cost_Savings",
    headlineLabel: "Est. Cost Savings",
    headlineDesc: "savings estimate",
    fallback: { key: "Cost_Per_Task", label: "Cost per Task", desc: "measured cpt" },
  } as unknown as Parameters<typeof resolveHero>[1]
  const groupsWith = (savingsEnv: object) => ({
    "Token Efficiency": {
      Estimated_Cost_Savings: { val: "0.0", delta: "+0.0", trend: "neutral", history: [],
        is_percent: false, is_count: false, is_simulated: false, tier: "AUTO", timestamp: "", ...savingsEnv },
      Cost_Per_Task: { val: "8.4", delta: "0", trend: "neutral", history: [],
        is_percent: false, is_count: false, is_simulated: false, tier: "DERIVED", timestamp: "", calibrated: true },
    },
  })

  it("falls back to the measured metric when the headline has a data gap", () => {
    const hero = resolveHero(groupsWith({ calibrated: true, data_gap: true }) as unknown as Parameters<typeof resolveHero>[0], meta)
    expect(hero.fallbackActive).toBe(true)
    expect(hero.label).toBe("Cost per Task")
    expect(hero.val).toBe("8.4")
  })

  it("keeps the headline when calibrated with no data gap", () => {
    const hero = resolveHero(groupsWith({ val: "12.5", calibrated: true, data_gap: false }) as unknown as Parameters<typeof resolveHero>[0], meta)
    expect(hero.fallbackActive).toBe(false)
    expect(hero.label).toBe("Est. Cost Savings")
  })
})

describe("isProEntitled", () => {
  it("unlocks only for an explicit pro tier", () => {
    expect(isProEntitled({ license: { tier: "pro" } } as WIDPayload)).toBe(true)
    expect(isProEntitled({ license: { tier: "free" } } as WIDPayload)).toBe(false)
    expect(isProEntitled({} as WIDPayload)).toBe(false)
  })
})

describe("what the Overview shows", () => {
  const reflex = (id: string) => ({ id, tier: "HIGH", source: "metric", message: "" }) as Reflex
  const payload = {
    license: { tier: "pro" },
    reflexes: [reflex("metric:bow:Error_Rate"), reflex("metric:bow:Governance_Pass_Rate"), reflex("kill_chain:13")],
    advisory_reflexes: [reflex("metric:arts:Doc_Parity_Issues")],
    needs_attention: { count: 2, items: [{ metric: "Error_Rate", pillar: "bow" }, { metric: "Doc_Parity_Issues", pillar: "arts" }] },
  } as unknown as WIDPayload

  it("leaves out retired metrics and never offers a run button for an advisory one", () => {
    expect(visibleReflexes(payload).map((r) => [r.id, r.auto_remediable])).toEqual([
      ["metric:bow:Governance_Pass_Rate", undefined], ["kill_chain:13", undefined], ["metric:arts:Doc_Parity_Issues", false],
    ])
    expect(visibleAttention(payload)).toMatchObject({ count: 1 })
  })
})
