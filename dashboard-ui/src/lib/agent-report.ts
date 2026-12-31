/** Reads the text that `bin/run_agent.py` prints: the agent's report, then the rival's check of it.
 *  The report is model text and may lie. `run_agent.py` makes any "Independent check" heading inside it
 *  plain text, so the one line that is exactly that heading is the start of the rival's part. */

export type FindingVerdict = "confirmed" | "refuted" | "suspect" | "unchecked"

export interface AgentFinding {
  title: string
  body: string
  /** Null when no rival ran, or has not finished yet. */
  verdict: FindingVerdict | null
  reason: string
}

export interface AgentReport {
  summary: string
  findings: AgentFinding[]
  checkedBy: string | null
  checkNote: string | null
  notes: string[]
}

const CHECK_HEADING = "## Independent check"
const SECTION = /^## +(.+)$/
const FINDING = /^#{3,4} *(\d{1,3})[.):] *(.*)$/
const NONE = /^[*_]*(none|no findings)[*_]*\.?[*_]*$/i
const PROGRESS = /^.+ is now trying to refute the findings\.$/
const CHECKED_BY = /^(.+?) tried to refute what .+ found\.$/
const VERDICT = /^- Finding (\d{1,3}): \*\*(confirmed|refuted|suspect|unchecked)\*\*\. ?(.*)$/
const SAVED = /^Report saved: /
const APPROVALS = /^\(The approvals list was not updated: /

interface Section { title: string; lines: string[] }

/** The findings of the section, by the same headings that `run_agent.py` numbers its verdicts by. */
function readFindings(lines: string[]): (AgentFinding & { number: number })[] {
  if (NONE.test(lines.join("\n").trim())) return []
  const found: { number: number; title: string; body: string[] }[] = []
  const before: string[] = []
  for (const line of lines) {
    const match = FINDING.exec(line)
    if (match) found.push({ number: Number(match[1]), title: `${match[1]}. ${match[2]}`, body: [] })
    else (found.at(-1)?.body ?? before).push(line)
  }
  // Text without a numbered heading is still shown.
  if (before.length) found.unshift({ number: 0, title: "Not numbered", body: before })
  return found.map(({ number, title, body }) => ({ number, title, body: body.join("\n"), verdict: null, reason: "" }))
}

/** Null until there is a "Findings" section, so the caller can show the plain lines. */
export function parseAgentReport(output: string[]): AgentReport | null {
  const lines = output.map((line) => line.trimEnd()).filter(Boolean)
  const checkAt = lines.indexOf(CHECK_HEADING)
  const savedAt = lines.findLastIndex((line, i) => i > checkAt && SAVED.test(line))
  const end = savedAt < 0 ? lines.length : savedAt
  const footer = lines.slice(end).map((line) => line.trim())

  const preamble: string[] = []
  const sections: Section[] = []
  for (const line of lines.slice(0, checkAt < 0 ? end : checkAt)) {
    const match = SECTION.exec(line)
    if (match) sections.push({ title: match[1], lines: [] })
    else (sections.at(-1)?.lines ?? preamble).push(line)
  }
  const at = (name: RegExp) => sections.findIndex((section) => name.test(section.title))
  const findingsAt = at(/^Findings/)
  if (findingsAt < 0) return null
  const summaryAt = at(/^Summary/i)

  // What the script itself prints between the report and the check lands in the last section.
  const last = sections[sections.length - 1]
  const progressAt = last.lines.findIndex((line) => PROGRESS.test(line))
  const tail = progressAt < 0 ? [] : last.lines.splice(progressAt)

  const findings = readFindings(sections[findingsAt].lines)
  let checkedBy: string | null = null
  const checkNotes: string[] = []
  if (checkAt < 0) {
    const progress = tail.findLast((line) => PROGRESS.test(line))
    if (progress && savedAt < 0) checkNotes.push(progress)
  } else {
    for (const finding of findings) finding.verdict = "unchecked"
    lines.slice(checkAt + 1, end).forEach((line, i) => {
      const verdict = VERDICT.exec(line)
      const finding = verdict && findings.find((item) => item.number === Number(verdict[1]))
      const by = i === 0 ? CHECKED_BY.exec(line) : null
      if (by) checkedBy = by[1]
      else if (verdict && finding) {
        finding.verdict = verdict[2] as FindingVerdict
        finding.reason = verdict[3]
      } else checkNotes.push(line)
    })
  }

  return {
    summary: sections[summaryAt]?.lines.join("\n") ?? "",
    findings: findings.map(({ title, body, verdict, reason }) => ({ title, body, verdict, reason })),
    checkedBy,
    checkNote: checkNotes.join("\n") || null,
    notes: [
      ...sections.filter((_, i) => i !== findingsAt && i !== summaryAt).map((s) => `${s.title}:${s.lines.length > 1 ? "\n" : " "}${s.lines.join("\n")}`),
      ...preamble.filter((line) => APPROVALS.test(line)),
      ...tail.filter((line) => !PROGRESS.test(line)),
      ...footer,
    ],
  }
}
