/** The Reports tab's weekly audit, worked out from the dashboard's own payload. Rules only: no model writes or
 *  reviews it, so everything it says can be traced to a metric, its limits and its weekly readings. */
import { METRIC_DOCS, flatten, metricLabel } from "@/lib/data"
import { isPillarUnlocked, num } from "@/lib/metrics"
import { metricReading, reportedMetric } from "@/lib/metric-policy"
import { metricStatus } from "@/lib/slo"
import { PILLARS, type MetricEnvelope, type PillarKey, type WIDPayload } from "@/types"

export type FindingStatus = "FAIL" | "WARN" | "OK"
export type Rule = NonNullable<MetricEnvelope["rule"]>
export interface WeekPoint { label: string; value: number }
export interface Finding {
  id: string; pillar: PillarKey; metric: string; name: string; status: FindingStatus; needsHuman: boolean
  reading: number; display: string; unit: string; rule?: Rule; points: WeekPoint[]
  headline: string; change: string; what: string; fix: string; command?: string
}
export interface AuditPillar { key: PillarKey; label: string; category: string; accent: string; unlocked: boolean; findings: Finding[] }
export interface Tally { FAIL: number; WARN: number; OK: number }

const PER_PILLAR = 3
const SEVERITY: Record<FindingStatus, number> = { FAIL: 2, WARN: 1, OK: 0 }

export function fmtReading(v: number): string {
  const abs = Math.abs(v)
  if (abs >= 1e6) return `${(v / 1e6).toFixed(1)}M`
  if (abs >= 1e4) return Math.round(v).toLocaleString("en-US")
  if (Number.isInteger(v)) return String(v)
  return String(+v.toFixed(abs < 1 ? 2 : 1))
}

/** "2026-12-14" reads as "Dec 14", in UTC so a week never shifts by a day. */
export function weekLabel(iso: string): string {
  const d = new Date(`${iso.slice(0, 10)}T00:00:00Z`)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" })
}

const sessionsIn = (payload: WIDPayload): number =>
  num(flatten(payload.pillars, "bow").find((m) => m.key === "Session_Count")?.env.val ?? "")

function headlineFor(status: FindingStatus, rule: Rule | undefined, unit: string): string {
  if (!rule) return status === "OK" ? "On target" : "Needs attention"
  const limit = (v: number) => `${fmtReading(v)}${unit === "%" ? "%" : ""}`
  if (status === "OK") return `Within its limit of ${limit(rule.warn)}`
  return status === "FAIL" ? `Past its fail limit of ${limit(rule.fail)}` : `Past its warning limit of ${limit(rule.warn)}`
}

function changeFor(points: WeekPoint[], unit: string): string {
  if (points.length < 2) return ""
  const suffix = unit === "%" ? "%" : ""
  const first = `${fmtReading(points[0].value)}${suffix}`, last = `${fmtReading(points[points.length - 1].value)}${suffix}`
  const since = `since ${weekLabel(points[0].label)}`
  if (first === last) return `Unchanged at ${last} ${since}.`
  return `${points[points.length - 1].value > points[0].value ? "Up" : "Down"} from ${first} to ${last} ${since}.`
}

/** The advice text names a skill first. The metric's own command wins, so a card and the action list never disagree. */
const fixFor = (fix: string, command?: string): string =>
  command?.startsWith("/") ? fix.replace(/^\/[a-z][\w-]*/, command.split(" ")[0]) : fix

/** Every pillar in order, security first: all its metrics that need action, then its heaviest passing ones up to three. */
export function weeklyAudit(payload: WIDPayload): AuditPillar[] {
  const sessions = sessionsIn(payload)
  return [...PILLARS].sort((a, b) => Number(b.key === "sword") - Number(a.key === "sword")).map((p) => {
    const unlocked = isPillarUnlocked(payload, p.key)
    const meta = { key: p.key, label: p.label, category: p.category, accent: p.accent, unlocked }
    if (!unlocked) return { ...meta, findings: [] }
    const findings = flatten(payload.pillars, p.key).flatMap(({ group, key, env }): (Finding & { weight: number })[] => {
      if (!reportedMetric(p.key, key) || !metricReading(env)) return []
      const slo = metricStatus(env)
      if (slo === "INFO" || slo === "NODATA") return []
      const perSession = env.rule?.per === "session" && sessions > 0
      const unit = perSession ? "per session" : env.is_percent ? "%" : ""
      const reading = perSession ? num(env.val) / sessions : num(env.val)
      const status: FindingStatus = slo === "needs:human" ? "FAIL" : slo
      const weeks = payload.weekly_trends?.[`${p.key}/${group}/${key}`] ?? []
      // The payload's own reading joins the weekly line only when it also covers seven days.
      const points = weeks.length >= 2 && payload.window?.days === 7
        ? [...weeks, { label: payload.timestamp.slice(0, 10), value: reading }] : weeks
      const doc = METRIC_DOCS[key]
      return [{
        id: `audit-${p.key}-${group}-${key}`.replace(/[^A-Za-z0-9-]/g, "_"), pillar: p.key, metric: key, name: metricLabel(key),
        status, needsHuman: slo === "needs:human", reading, display: fmtReading(reading), unit, rule: env.rule, points,
        headline: headlineFor(status, env.rule, unit), change: changeFor(points, unit),
        what: doc?.what ?? "", fix: fixFor(doc?.fix ?? "", env.mitigation_command), command: env.mitigation_command, weight: env.rule?.weight ?? 0,
      }]
    }).sort((a, b) => SEVERITY[b.status] - SEVERITY[a.status] || b.weight - a.weight || a.name.localeCompare(b.name))
    const acting = findings.filter((f) => f.status !== "OK").length
    return { ...meta, findings: findings.slice(0, Math.max(acting, PER_PILLAR)) }
  })
}

export function tally(findings: Finding[]): Tally {
  const t: Tally = { FAIL: 0, WARN: 0, OK: 0 }
  for (const f of findings) t[f.status] += 1
  return t
}

/** What to do first: failing before warning, across pillars. */
export const actionsInOrder = (pillars: AuditPillar[]): Finding[] =>
  pillars.flatMap((p) => p.findings).filter((f) => f.status !== "OK").sort((a, b) =>
    SEVERITY[b.status] - SEVERITY[a.status] || (b.rule?.weight ?? 0) - (a.rule?.weight ?? 0))
