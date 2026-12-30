import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import { createElement } from "react"
import { renderToStaticMarkup } from "react-dom/server"
import { describe, expect, it } from "vitest"

import { MetricDialog } from "@/components/MetricDialog"
import { PillarGrid } from "@/components/PillarGrid"
import { PillarPage } from "@/components/PillarPage"
import { ScoringRubric } from "@/components/ScoringRubric"
import { METRIC_ADVICE, METRIC_DOCS, METRIC_LABELS, flatten, metricLabel } from "@/lib/data"
import { METRIC_POLICY, reportedMetric, retiredMetric } from "@/lib/metric-policy"
import { resolveHero, visibleReflexes } from "@/lib/metrics"
import { derivePillarRows } from "@/lib/pillar-row"
import { SHORTCUTS, resolveShortcut } from "@/lib/shortcuts"
import { PILLARS, type MetricEnvelope, type PillarKey, type WIDPayload } from "@/types"

const sample = JSON.parse(readFileSync(resolve(__dirname, "../public/wid_payload.json"), "utf8")) as WIDPayload
const tier = (t: "free" | "pro"): WIDPayload => ({ ...sample, license: { tier: t } })
const page = (pk: PillarKey, p = tier("pro")) => renderToStaticMarkup(createElement(PillarPage, { payload: p, pk, onSelectMetric: () => {} }))
const grid = (p: WIDPayload, isDemo = false) => renderToStaticMarkup(createElement(PillarGrid, { payload: p, onSelect: () => {}, isDemo }))
const dialog = (pk: PillarKey, key: string) => renderToStaticMarkup(createElement(MetricDialog, {
  metric: flatten(sample.pillars, pk).find((m) => m.key === key)!, pk, color: `var(--${pk})`, onClose: () => {},
}))
const kept = METRIC_POLICY.filter((p) => p.runtime_pillar && p.decision !== "retire")

describe("the keep and retire list", () => {
  it("names, explains and advises on every kept metric in plain words", () => {
    for (const { metric } of kept) {
      expect(METRIC_LABELS[metric], metric).toBeTruthy()
      expect(METRIC_DOCS[metric]?.what, metric).toBeTruthy()
    }
    for (const { metric } of kept.filter((p) => p.decision === "keep")) expect(METRIC_ADVICE[metric], metric).toBeTruthy()
    for (const text of Object.values(METRIC_ADVICE)) expect(text).not.toMatch(/(^|\s)\/[a-z]|\.py|--|`/)
  })

  it("keeps every pillar's main number and its stand-in", () => {
    for (const p of PILLARS) for (const key of [p.headline, p.fallback?.key]) if (key) expect(reportedMetric(p.key, key), key).toBe(true)
  })

  it("shows retired metrics only behind the closed history control", () => {
    const html = page("bow")
    const cards = html.slice(html.indexOf("metric-grid"), html.indexOf("metric-history-bow"))
    for (const m of flatten(sample.pillars, "bow")) {
      if (retiredMetric("bow", m.key)) expect(cards).not.toContain(`metric-card-bow.${m.key}"`)
    }
    expect(html).toMatch(/id="metric-history-bow-rows" hidden=""/)
  })
})

describe("Overview rows", () => {
  it("shows Free no reading from a Pro pillar", () => {
    const rows = derivePillarRows(tier("free"))
    expect(rows.filter((r) => r.locked).map((r) => r.key)).toEqual(["bow", "brush", "arts"])
    for (const r of rows.filter((x) => x.locked)) expect([r.hero.text, r.counts.fail, r.counts.warn]).toEqual(["—", 0, 0])
    const html = grid(tier("free"))
    expect(html).not.toContain("47.8")
    expect(html.match(/class="pro-tag"/g)).toHaveLength(3)
  })

  it("marks the paid pillars in the demo, which shows them in full", () => {
    const html = grid(tier("pro"), true)
    expect(html.match(/class="pro-tag"/g)).toHaveLength(3)
    expect(html).toContain("47.8")
  })

  it("marks the spend figure as an estimate on the Overview and its page", () => {
    expect(grid(tier("pro"))).toContain("ESTIMATE")
    expect(page("brush")).toContain("ESTIMATE")
    expect(page("sword").slice(0, 4000)).not.toContain("ESTIMATE")
  })
})

describe("main numbers", () => {
  const bow = PILLARS.find((p) => p.key === "bow")!
  const env = (over: Partial<MetricEnvelope>) => ({ val: "0", delta: "0", trend: "neutral", history: [], is_simulated: false, calibrated: true, ...over }) as MetricEnvelope
  it("uses the stand-in when no scheduled job was ever recorded, and shows a dash when neither has a reading", () => {
    expect(resolveHero({ G: { Governance_Pass_Rate: env({ val: "91" }) } }, bow)).toMatchObject({ key: "Governance_Pass_Rate", val: "91", fallbackActive: true })
    expect(resolveHero({ G: { Scheduled_Job_Failures: env({ data_gap: true }) } }, bow).val).toBeNull()
  })
})

describe("needs attention", () => {
  it("names each metric the way the rest of the screen does", () => {
    const text = visibleReflexes(tier("pro")).map((r) => r.message).join(" ")
    expect(text).toContain("Documentation gaps is at 30")
    expect(text).not.toMatch(/Doc Parity Issues|Kill Chains Open|Governance Pass Rate/)
  })
})

describe("metric pop-up", () => {
  it("says what the number means and what to do, without a command", () => {
    const html = dialog("arts", "Doc_Parity_Issues")
    expect(html).toContain("What to do")
    expect(html).toContain("5 over the fail line")
    expect(html).not.toMatch(/\/wiki|<code/)
  })
  it("gives no advice for a metric within its limits", () => expect(dialog("sword", "Secrets_Detected")).not.toContain("What to do"))
})

describe("scoring rubric", () => {
  it("lists the limits of reported metrics only", () => {
    const html = renderToStaticMarkup(createElement(ScoringRubric, { payload: tier("pro") }))
    expect(html).toContain(metricLabel("Doc_Parity_Issues"))
    expect(html).not.toContain('data-metric="Error_Rate"')
  })
})

describe("keyboard shortcuts", () => {
  const press = (key: string, over = {}) => resolveShortcut({ key, ctrlKey: false, metaKey: false, altKey: false, editable: false, ...over })
  it("only move around the page", () => {
    expect(new Set(SHORTCUTS.map((s) => s.action.type))).toEqual(new Set(["view", "help"]))
    expect(press("1")).toEqual({ type: "view", view: "overview" })
    expect(press("6")).toEqual({ type: "view", view: "reports" })
  })
  it("stay off while typing, with a modifier, or when switched off", () => {
    for (const over of [{ editable: true }, { ctrlKey: true }, { metaKey: true }, { altKey: true }, { enabled: false }]) expect(press("2", over)).toBeNull()
  })
})
