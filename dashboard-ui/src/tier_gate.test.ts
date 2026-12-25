import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import { createElement } from "react"
import { renderToStaticMarkup } from "react-dom/server"
import { describe, expect, it } from "vitest"

import { PillarPage } from "@/components/PillarPage"
import { flatten, metricLabel } from "@/lib/data"
import { isPillarUnlocked, isReflexUnlocked, visibleAttention } from "@/lib/metrics"
import type { PillarKey, WIDPayload } from "@/types"

const sample = JSON.parse(readFileSync(resolve(__dirname, "../public/wid_payload.json"), "utf8")) as WIDPayload
const withTier = (tier?: "free" | "pro"): WIDPayload => ({ ...sample, license: tier ? { tier } : undefined })
const render = (payload: WIDPayload, pk: PillarKey) =>
  renderToStaticMarkup(createElement(PillarPage, {
    payload, pk, onSelectMetric: () => {},
    reflexProps: { dismissed: new Set<string>(), onDismiss: () => {}, onSelect: () => {} },
  }))

describe("Free is the whole Security pillar, Pro is all four", () => {
  it("opens only Sword without a Pro license, and all four with one", () => {
    for (const payload of [withTier(), withTier("free")]) {
      expect((["bow", "sword", "brush", "arts"] as const).filter((pk) => isPillarUnlocked(payload, pk))).toEqual(["sword"])
    }
    expect((["bow", "sword", "brush", "arts"] as const).every((pk) => isPillarUnlocked(withTier("pro"), pk))).toBe(true)
  })

  it("shows every Security metric in Free, with nothing locked", () => {
    const html = render(withTier("free"), "sword")
    for (const m of flatten(sample.pillars, "sword")) expect(html).toContain(metricLabel(m.key).replace("&", "&amp;"))
    expect(html).not.toContain("part of Pro")
  })

  it("names a Pro pillar's metrics in Free without rendering its summary or metric cards", () => {
    for (const pk of ["bow", "brush", "arts"] as const) {
      const html = render(withTier("free"), pk)
      expect(html).toContain("is part of Pro")
      expect(html).not.toContain(`glass-${pk}-card`)
      expect(render(withTier("pro"), pk)).toContain(`glass-${pk}-card`)
    }
  })

  it("keeps Pro pillars' findings out of the Free overview but never hides system reflexes", () => {
    const free = withTier("free")
    expect(isReflexUnlocked(free, "metric:bow:Error_Rate")).toBe(false)
    expect(isReflexUnlocked(free, "metric:sword:Open_CVEs")).toBe(true)
    expect(isReflexUnlocked(free, "kill_chain:13")).toBe(true)
    const na = { count: 2, items: [{ metric: "Open_CVEs", pillar: "sword" }, { metric: "Error_Rate", pillar: "bow" }] }
    const payload = { ...free, needs_attention: na } as unknown as WIDPayload
    expect(visibleAttention(payload)?.count).toBe(1)
    expect(visibleAttention({ ...payload, license: { tier: "pro" } })?.count).toBe(2)
  })
})

describe("dashboard promises only what ships", () => {
  const app = readFileSync(resolve(__dirname, "App.tsx"), "utf8")
  const css = readFileSync(resolve(__dirname, "index.css"), "utf8")
  it("offers no 14, 30 or 90 day windows, which no tier provides", () => {
    expect(app).not.toMatch(/"(14|30|90)d"/)
  })
  it("has no endless animations", () => expect(css).not.toContain("infinite"))
})
