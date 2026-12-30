import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import { createElement } from "react"
import { renderToStaticMarkup } from "react-dom/server"
import { describe, expect, it } from "vitest"

import { WeeklyAudit } from "@/components/WeeklyAudit"
import { actionsInOrder, weeklyAudit } from "@/lib/weekly-audit"
import type { MetricEnvelope, WIDPayload } from "@/types"

const env = (over: Partial<MetricEnvelope>): MetricEnvelope => ({
  val: "0", delta: "0", trend: "neutral", history: [], is_percent: false, is_count: true, is_simulated: false,
  tier: "AUTO", timestamp: "", status: "OK", rule: { dir: "lower", warn: 5, fail: 25, weight: 1 }, ...over,
})
const payload = (tier: "free" | "pro", over: Partial<WIDPayload> = {}) => ({
  timestamp: "2026-12-24T12:00:00Z", window: { days: 7, records: 20 }, license: { tier },
  pillars: {
    sword: { Vulnerability: { Open_CVEs: env({ val: "7", status: "WARN", mitigation_command: "/pip-safe-upgrade" }) } },
    bow: { Activity: { Session_Count: env({ val: "20", status: undefined, rule: undefined }) } },
    brush: { Health: { Unmeasured: env({ is_simulated: true }) } },
    arts: {
      Docs: { Doc_Parity_Issues: env({ val: "30", status: "FAIL", mitigation_command: "/doc-sync run" }) },
      Interaction: { Rework_Loops: env({ status: "FAIL" }), Sample_Rate: env({ val: "10", rule: { dir: "lower", warn: 1, fail: 3, weight: 2, per: "session" } }) },
    },
  },
  ...over,
}) as unknown as WIDPayload
const render = (p: WIDPayload, isDemo = false) => renderToStaticMarkup(createElement(WeeklyAudit, { payload: p, isDemo }))
const find = (p: WIDPayload, metric: string) => weeklyAudit(p).flatMap((x) => x.findings).find((f) => f.metric === metric)!

describe("weekly audit findings", () => {
  it("leaves out metrics with no target, no reading, or that are retired", () => {
    expect(weeklyAudit(payload("pro")).flatMap((p) => p.findings).map((f) => f.metric))
      .toEqual(["Open_CVEs", "Doc_Parity_Issues", "Sample_Rate"])
  })

  it("leaves out a metric whose source is missing, which its pillar page calls unavailable", () => {
    const p = payload("pro")
    p.pillars.sword.Vulnerability.Open_CVEs.data_gap = true
    expect(find(p, "Open_CVEs")).toBeUndefined()
  })

  it("names the period the numbers cover", () => {
    expect(render(payload("pro"))).toContain("This week")
    expect(render(payload("pro", { window: { days: 30, records: 20 } } as Partial<WIDPayload>))).toContain("Last 30 days")
  })

  it("names the metric's own command in the next step", () => {
    expect(find(payload("pro"), "Doc_Parity_Issues").fix).toMatch(/^\/doc-sync reconciles/)
  })

  it("states the limit a metric crossed, and grades per-session metrics per session", () => {
    expect(find(payload("pro"), "Doc_Parity_Issues").headline).toBe("Past its fail limit of 25")
    expect(find(payload("pro"), "Open_CVEs").headline).toBe("Past its warning limit of 5")
    expect(find(payload("pro"), "Sample_Rate")).toMatchObject({ reading: 0.5, unit: "per session", headline: "Within its limit of 1" })
  })

  it("puts failing metrics before warnings in the action list", () => {
    expect(actionsInOrder(weeklyAudit(payload("pro"))).map((f) => f.metric)).toEqual(["Doc_Parity_Issues", "Open_CVEs"])
  })

  it("adds this week's reading to the weekly line only when it also covers seven days", () => {
    const weekly_trends = { "arts/Docs/Doc_Parity_Issues": [{ label: "2026-12-07", value: 12 }, { label: "2026-12-14", value: 21 }] }
    const f = find(payload("pro", { weekly_trends }), "Doc_Parity_Issues")
    expect(f.points.map((p) => p.value)).toEqual([12, 21, 30])
    expect(f.change).toBe("Up from 12 to 30 since Dec 7.")
    expect(find(payload("pro", { weekly_trends, window: { days: 30, records: 20 } }), "Doc_Parity_Issues").points).toHaveLength(2)
  })
})

describe("weekly audit page", () => {
  it("keeps the paid pillars' findings out of Free", () => {
    const html = render(payload("free"))
    expect(html).toContain("Open CVEs finding")
    expect(html).not.toContain("Past its fail limit of 25")
    expect(html).toContain("Arts findings are part of Pro.")
  })

  it("shows every pillar in the demo and names the paid ones", () => {
    const html = render(payload("pro"), true)
    expect(html).toContain("Past its fail limit of 25")
    for (const label of ["Bow", "Brush", "Arts"]) expect(html).toContain(`${label} findings are part of the paid version.`)
    expect(html).not.toContain("Sword findings are part of the paid version.")
    expect(render(payload("pro"))).not.toContain("part of the paid version")
  })

  it("claims no AI reviewer, which the product does not ship", () => {
    expect(render(payload("pro"), true)).toContain("No AI model writes or reviews it")
  })
})

describe("hosted demo", () => {
  const app = readFileSync(resolve(__dirname, "App.tsx"), "utf8")
  it("opens every pillar and has no Free/Pro switch", () => {
    expect(app).toContain('isDemo ? { ...loaded, license: { tier: "pro" as const } } : loaded')
    expect(app).not.toContain("setDemoPro")
  })
  it("reads its report log the way an install does, not from text in the bundle", () => {
    expect(app).not.toContain("DEMO_REPORTS")
  })
})
