import { createElement, isValidElement, type ReactElement, type ReactNode } from "react"
import { renderToStaticMarkup } from "react-dom/server"
import { describe, expect, it, vi } from "vitest"

import { RivalSetting, RivalSettingView, type RivalSettingViewProps } from "@/components/RivalSetting"
import { loadRival, saveRival, type RivalStatus } from "@/lib/rival"

const autoNotice = "A second tool gets the report.\nIt can read other files."
const codexNotice = "Codex gets the report.\nIt can read other files."
const codexProblem = "No codex command was found on this machine yet."

const payload: RivalStatus = {
  pro: true,
  setting: "off",
  installed: ["codex", "grok"],
  tools: { claude: "Claude Code", codex: "Codex", gemini: "Gemini CLI", grok: "Grok Build" },
  notices: { auto: autoNotice, claude: "Claude notice", codex: codexNotice, gemini: "Gemini notice", grok: "Grok notice" },
  problems: { auto: "", claude: "", codex: "", gemini: "", grok: "" },
}
const status = (over: Partial<RivalStatus> = {}): RivalStatus => ({ ...payload, ...over })
const respond = (body: unknown, ok = true) => vi.fn().mockResolvedValue({ ok, json: async () => body })
const badJson = { ok: true, json: async () => { throw new Error("bad") } }

const view = (over: Partial<RivalSettingViewProps> = {}): RivalSettingViewProps => ({
  status: status(), panel: false, choice: "auto", error: "", pending: false,
  onOpen: vi.fn(), onCancel: vi.fn(), onChoose: vi.fn(), onAgree: vi.fn(), onTurnOff: vi.fn(), ...over,
})
const markup = (over: Partial<RivalSettingViewProps> = {}) =>
  renderToStaticMarkup(createElement(RivalSettingView, view(over)))

type Control = { disabled?: boolean; onClick?: () => void; onChange?: () => void }
/** Every button by its label and every radio by its value. */
function controls(props: RivalSettingViewProps): Record<string, Control> {
  const found: Record<string, Control> = {}
  const walk = (node: ReactNode) => {
    if (Array.isArray(node)) return node.forEach(walk)
    if (!isValidElement(node)) return
    const el = node as ReactElement<Control & { children?: ReactNode; value?: string }>
    if (el.type === "button") found[String(el.props.children)] = el.props
    if (el.type === "input") found[String(el.props.value)] = el.props
    walk(el.props.children)
  }
  walk(RivalSettingView(props))
  return found
}

describe("loadRival", () => {
  it("reads the setting", async () => {
    const fetcher = respond(payload)
    expect(await loadRival(fetcher)).toEqual(payload)
    expect(fetcher).toHaveBeenCalledWith("/api/agents/rival", { cache: "no-store" })
  })

  it("returns null on an error status, a malformed body or a network failure", async () => {
    for (const body of [null, ["auto"], { ...payload, pro: "yes" }, { ...payload, setting: "gpt" },
      { ...payload, installed: "codex" }, { ...payload, tools: { codex: 1 } }, { ...payload, notices: [] }]) {
      expect(await loadRival(respond(body))).toBeNull()
    }
    expect(await loadRival(respond(payload, false))).toBeNull()
    expect(await loadRival(vi.fn().mockResolvedValue(badJson))).toBeNull()
    expect(await loadRival(vi.fn().mockRejectedValue(new Error("offline")))).toBeNull()
  })
})

describe("saveRival", () => {
  it("posts the setting and returns the saved value", async () => {
    const fetcher = respond({ setting: "auto", ignored: true })
    expect(await saveRival("auto", fetcher)).toEqual({ setting: "auto" })
    expect(fetcher).toHaveBeenCalledWith("/api/agents/rival", expect.objectContaining({ method: "POST", body: '{"setting":"auto"}' }))
  })

  it("throws the server's words, or its own when there are none", async () => {
    await expect(saveRival("auto", respond({ error: "The rival is part of Order Samurai Pro." }, false)))
      .rejects.toThrow("The rival is part of Order Samurai Pro.")
    for (const fetcher of [respond({ setting: "" }), respond({ nope: true }), respond(null, false),
      vi.fn().mockResolvedValue(badJson), vi.fn().mockRejectedValue(new Error("offline"))]) {
      await expect(saveRival("auto", fetcher)).rejects.toThrow("The rival setting could not be saved.")
    }
  })
})

describe("the rival setting", () => {
  it("renders nothing while loading", () => {
    expect(renderToStaticMarkup(createElement(RivalSetting))).toBe("")
  })

  it("has no control without Pro", () => {
    const html = markup({ status: status({ pro: false, setting: "auto" }), panel: true, error: "nope" })
    expect(html).toContain("Pro adds a rival")
    expect(html).not.toMatch(/<button|<input|nope/)
  })

  it("asks for agreement before anything is turned on", () => {
    const props = view()
    expect(Object.keys(controls(props))).toEqual(["Turn on..."])
    controls(props)["Turn on..."].onClick?.()
    expect(props.onOpen).toHaveBeenCalledTimes(1)
    expect(props.onAgree).not.toHaveBeenCalled()
  })

  it("shows only installed tools, and the notice and problem of the chosen one", () => {
    const props = view({ panel: true, choice: "codex", status: status({ problems: { ...payload.problems, codex: codexProblem } }) })
    const html = markup(props)
    expect(html).toContain(codexNotice)
    expect(html).not.toContain(autoNotice)
    expect(html).toContain(codexProblem)
    expect(html.match(/checked=""/g)).toHaveLength(1)
    const found = controls(props)
    expect(Object.keys(found)).toEqual(["auto", "codex", "grok", "Agree and turn on", "Cancel"])
    found.auto.onChange?.()
    expect(props.onChoose).toHaveBeenCalledWith("auto")
    found["Agree and turn on"].onClick?.()
    expect(props.onAgree).toHaveBeenCalledTimes(1)
    found.Cancel.onClick?.()
    expect(props.onCancel).toHaveBeenCalledTimes(1)
  })

  it("cannot be agreed to without a notice, or for a tool that is not installed", () => {
    const blank = status({ notices: { ...payload.notices, auto: " \n " } })
    expect(controls(view({ panel: true, status: blank }))["Agree and turn on"]).toBeUndefined()
    expect(markup({ panel: true, status: blank })).toContain("The notice for this choice is missing")
    expect(controls(view({ panel: true, choice: "claude" }))["Agree and turn on"]).toBeUndefined()
  })

  it("names the rival when it is on, with any problem, and can turn it off", () => {
    const props = view({ status: status({ setting: "codex", problems: { ...payload.problems, codex: codexProblem } }) })
    const html = markup(props)
    expect(html).toContain("Rival on: Codex")
    expect(html).toContain(codexProblem)
    expect(Object.keys(controls(props))).toEqual(["Turn off", "Change..."])
    controls(props)["Turn off"].onClick?.()
    expect(props.onTurnOff).toHaveBeenCalledTimes(1)
    expect(markup({ status: status({ setting: "auto" }) })).toContain("Rival on: Automatic")
  })

  it("shows a save error with the panel open or closed", () => {
    for (const panel of [true, false]) expect(markup({ panel, error: "could not be saved" })).toMatch(/role="alert".*could not be saved/)
  })

  it("ignores every control while a save is pending", () => {
    const props = view({ panel: true, pending: true, status: status({ setting: "auto" }) })
    for (const control of Object.values(controls(props))) {
      expect(control.disabled).toBe(true)
      control.onClick?.()
      control.onChange?.()
    }
    for (const fn of [props.onAgree, props.onTurnOff, props.onOpen, props.onCancel, props.onChoose]) expect(fn).not.toHaveBeenCalled()
  })
})
