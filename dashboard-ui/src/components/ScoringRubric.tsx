import { NavIcon } from "@/components/NavIcon"
import { flatten, metricLabel, type FlatMetric } from "@/lib/data"
import { metricReading, retiredMetric } from "@/lib/metric-policy"
import { PILLARS, type MetricEnvelope, type PillarKey, type WIDPayload } from "@/types"

const HOW = [
  "Each metric has a warn line and a fail line.",
  "A pillar takes the status of its worst metric.",
  "Per-session metrics are divided by the number of sessions first.",
  "Retired and unavailable metrics are not counted.",
]

type MetricRule = NonNullable<MetricEnvelope["rule"]>
type GradedMetric = { key: string; name: string; rule: MetricRule }

/** The lines in force come from the payload, heaviest metric first. Never hardcode them: recalibration would outdate them. */
function gradedMetrics(metrics: FlatMetric[], pk: PillarKey): GradedMetric[] {
  return metrics
    .flatMap(({ key, env }) => (env.rule && !retiredMetric(pk, key) && metricReading(env) ? [{ key, name: metricLabel(key), rule: env.rule }] : []))
    .sort((a, b) => b.rule.weight - a.rule.weight || a.name.localeCompare(b.name))
}

function line(rule: MetricRule, value: number): string {
  const n = value >= 10000 ? `${Math.round(value / 1000)}k` : `${+value.toFixed(2)}`
  return rule.per === "session" ? `${n} per session` : n
}

/** Reports > Scoring Rubric: how a status is decided, and every warn and fail line in force. */
export function ScoringRubric({ payload }: { payload: WIDPayload }) {
  return (
    <div className="rubric">
      <div className="glass rubric-intro">
        <h3>How scoring works</h3>
        <ul data-testid="rubric-how">{HOW.map((point) => <li key={point}>{point}</li>)}</ul>
      </div>
      <div className="rubric-pillars">
        {PILLARS.map(({ key: pk, label, accent }) => {
          const rows = gradedMetrics(flatten(payload.pillars, pk), pk)
          return (
            <section key={pk} className={`glass-${pk}-card rubric-pillar`} aria-label={`${label} thresholds`}>
              <h4 style={{ color: accent }}><NavIcon k={pk} size={20} color={accent} />{label}</h4>
              {rows.length === 0 ? <p>No graded metrics.</p> : (
                <table>
                  <thead><tr><th scope="col">Metric</th><th scope="col">Better</th><th scope="col">Warn</th><th scope="col">Fail</th></tr></thead>
                  <tbody>{rows.map(({ key, name, rule }) => (
                    <tr key={key} data-testid="rubric-row" data-metric={key}>
                      <th scope="row">{name}</th><td>{rule.dir}</td><td className="mono">{line(rule, rule.warn)}</td><td className="mono">{line(rule, rule.fail)}</td>
                    </tr>
                  ))}</tbody>
                </table>
              )}
            </section>
          )
        })}
      </div>
    </div>
  )
}
