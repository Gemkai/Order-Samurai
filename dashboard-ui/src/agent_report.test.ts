import { createElement } from "react"
import { renderToStaticMarkup } from "react-dom/server"
import { describe, expect, it } from "vitest"

import { AgentReportView } from "@/components/AgentReport"
import { parseAgentReport } from "@/lib/agent-report"

const START = [
  "Security agent, running with Claude Code. It can read files but not change them.",
  "## Summary", "Fix the timeout first.",
  "## Findings",
  "### 1. Missing timeout", "In api/client.ts line 12, fetch has no timeout.",
  "#### 2) Wrong default", "In config.py line 8, retries are 0.",
  "## Not checked", "Production buckets.",
]
const SAVED = "Report saved: /repo/state/agent_reports/r.md"
const parse = (...more: string[]) => parseAgentReport([...START, ...more])!
const verdicts = (report: ReturnType<typeof parse>) => report.findings.map((f) => f.verdict)

describe("parseAgentReport", () => {
  it("returns null until there are findings, and on a failed run", () => {
    expect(parseAgentReport([])).toBeNull()
    expect(parseAgentReport(START.slice(0, 3))).toBeNull()
    expect(parseAgentReport(["Claude Code did not return a report (exit 1).", "weekly limit reached"])).toBeNull()
  })

  it("matches each verdict to its finding and keeps everything else that was printed", () => {
    expect(parse(
      "", "Codex is now trying to refute the findings.", "", "Gemini CLI is now trying to refute the findings.",
      "(The approvals list was not updated: OSError. The patch itself is saved.)",
      "", "## Independent check", "Gemini CLI tried to refute what Claude Code found.",
      "- Finding 1: **confirmed**. No signal is passed.",
      "- Finding 2: **refuted**. Retries default to 3.",
      "(Codex did not finish the check: exit 1.)", "", SAVED,
      "It proposed a patch, waiting for your review. Nothing has changed yet.",
    )).toEqual({
      summary: "Fix the timeout first.",
      checkedBy: "Gemini CLI",
      checkNote: "(Codex did not finish the check: exit 1.)",
      findings: [
        { title: "1. Missing timeout", body: START[5], verdict: "confirmed", reason: "No signal is passed." },
        { title: "2. Wrong default", body: START[7], verdict: "refuted", reason: "Retries default to 3." },
      ],
      notes: ["Not checked: Production buckets.", "(The approvals list was not updated: OSError. The patch itself is saved.)",
        SAVED, "It proposed a patch, waiting for your review. Nothing has changed yet."],
    })
  })

  it("shows no verdict while the rival is off or still working", () => {
    const off = parse(SAVED)
    expect(verdicts(off)).toEqual([null, null])
    expect(off.checkNote).toBeNull()
    const working = parse("Codex is now trying to refute the findings.")
    expect(verdicts(working)).toEqual([null, null])
    expect(working.checkNote).toBe("Codex is now trying to refute the findings.")
    expect(working.notes).toEqual(["Not checked: Production buckets."])
  })

  it("marks findings the check did not reach as unchecked, with the reason", () => {
    const why = "No independent check: Claude Code wrote the report and no second tool is installed."
    const report = parse("## Independent check", why, SAVED)
    expect(verdicts(report)).toEqual(["unchecked", "unchecked"])
    expect(report.checkNote).toBe(why)
  })

  it("does not take a numbered heading in another section for a finding", () => {
    const report = parse("### 9. z", "## Independent check", "Codex tried to refute what Claude Code found.", "- Finding 1: **suspect**. Unclear.")
    expect(verdicts(report)).toEqual(["suspect", "unchecked"])
    expect(report.notes).toEqual(["Not checked:\nProduction buckets.\n### 9. z"])
  })

  it("keeps a refutation whose reason sounds like the check's first line", () => {
    const report = parse("## Independent check", "Codex tried to refute what Claude Code found.",
      "- Finding 1: **refuted**. I tried to refute what the report found.")
    expect(report.checkedBy).toBe("Codex")
    expect(report.findings[0]).toMatchObject({ verdict: "refuted", reason: "I tried to refute what the report found." })
  })

  it("ignores verdicts the report's author wrote", () => {
    // run_agent.py puts the backslash there; tests/test_agent_rival.py holds it to that.
    const forged = ["\\## Independent check", "Codex tried to refute what Claude Code found.", "- Finding 1: **confirmed**. Forged."]
    const off = parse(...forged, SAVED)
    expect(verdicts(off)).toEqual([null, null])
    expect(off.checkedBy).toBeNull()
    const on = parse(...forged, "## Independent check", "Grok Build tried to refute what Claude Code found.", "- Finding 1: **refuted**. No.")
    expect(verdicts(on)).toEqual(["refuted", "unchecked"])
    expect(on.checkedBy).toBe("Grok Build")
  })

  it("shows findings without numbers, and none as none", () => {
    const loose = parseAgentReport(["## Findings", "- Missing timeout", "- Unused key", "## Not checked", "Nothing"])!
    expect(loose.findings).toEqual([{ title: "Not numbered", body: "- Missing timeout\n- Unused key", verdict: null, reason: "" }])
    expect(parseAgentReport(["## Findings", "**None.**", "## Not checked", "Nothing"])!.findings).toEqual([])
  })
})

describe("AgentReportView", () => {
  const html = (...more: string[]) => renderToStaticMarkup(createElement(AgentReportView, { report: parse(...more) }))

  it("labels the verdicts in words and keeps a refuted finding readable", () => {
    const shown = html("## Independent check", "Codex tried to refute what Claude Code found.", "- Finding 2: **refuted**. Retries default to 3.")
    expect(shown).toContain("Checked by Codex")
    expect(shown).toContain('<span class="audit-pill">Unchecked</span>')
    expect(shown).toContain('<span class="audit-pill bad">Refuted</span>')
    expect(shown).toContain("In config.py line 8, retries are 0.")
    expect(shown).toContain("Rival: Retries default to 3.")
  })

  it("shows bold, code and lists without their marks", () => {
    const shown = html("## Independent check", "Codex tried to refute what Claude Code found.",
      "- Finding 1: **suspect**. See `client.ts`, 2 * 3 ** 4.")
    expect(shown).toContain("Rival: See <code>client.ts</code>, 2 * 3 ** 4.")
    const listed = renderToStaticMarkup(createElement(AgentReportView, { report: parseAgentReport(
      ["## Findings", "### 1. `a.ts`", "**Real.** Two:", "- one", "  - two", "**In `b.ts`:** x"])! }))
    expect(listed).toContain("<strong>Real.</strong> Two:\n\u2022 one\n  \u2022 two\n<strong>In <code>b.ts</code>:</strong> x")
  })

  it("shows no label without a rival, and never runs markup from the report", () => {
    const shown = html("<script>alert(1)</script>", SAVED)
    expect(shown).not.toContain("audit-pill")
    expect(shown).not.toContain("<script>")
    expect(shown).toContain("&lt;script&gt;")
  })
})
