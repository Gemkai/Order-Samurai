// Threshold and share drawings for pillar metrics: a slim meter on the cards, and the full
// capsule meter and share bar in the metric dialog. Plain markup and SVG with a viewBox, so
// they also render in renderToStaticMarkup tests and size to their container.
import type { FlatMetric } from "@/lib/data"
import { num } from "@/lib/metrics"
import { meterScale, widgetKind } from "@/lib/widget-kind"

type Rule = NonNullable<FlatMetric["env"]["rule"]>

const TRACK = "var(--surface-3)"
const WARN = "var(--warn)"
const FAIL = "var(--sword)"
const caption: React.CSSProperties = { fontSize: "var(--text-caption)", color: "var(--muted-foreground)", lineHeight: 1.4 }

/** Compact number for captions: 232, 1.9k, 5.8B, 0.07. */
function compact(n: number): string {
  const a = Math.abs(n)
  if (a >= 1e9) return `${+(n / 1e9).toFixed(1)}B`
  if (a >= 1e6) return `${+(n / 1e6).toFixed(1)}M`
  if (a >= 1e4) return `${+(n / 1e3).toFixed(1)}k`
  if (a >= 100) return String(Math.round(n))
  return String(+n.toFixed(a >= 10 ? 1 : 2))
}

/** Card meter: the value on one thin track with its warn and fail marks. Nothing is drawn for a
 *  metric without comparable thresholds, or for one that is all clear. */
export function SlimMeter({ metric }: { metric: FlatMetric }) {
  const { env } = metric
  const kind = widgetKind(metric)
  if (!env.rule || env.rule.per || kind === "none" || kind === "clear") return null
  const pct = (x: number) => Math.max(0, Math.min(1, x / 100))
  const scale = env.is_percent
    ? { fill: pct(num(env.val)), warn: pct(env.rule.warn), fail: pct(env.rule.fail) }
    : meterScale(num(env.val), env.rule)
  const mark = (at: number, c: string) => (
    <span style={{ position: "absolute", top: -3, bottom: -3, width: 2, borderRadius: 1, background: c, left: `clamp(0px, calc(${at * 100}% - 1px), calc(100% - 2px))` }} />
  )
  return (
    <div aria-hidden style={{ position: "relative", height: 5, borderRadius: 3, background: TRACK, margin: "3px 0" }}>
      <span style={{ position: "absolute", inset: 0, right: "auto", width: `${scale.fill * 100}%`, borderRadius: 3,
        background: env.status === "FAIL" || env.status === "needs:human" ? FAIL : env.status === "WARN" ? WARN : "var(--text-soft)", opacity: 0.8 }} />
      {mark(scale.warn, WARN)}
      {mark(scale.fail, FAIL)}
    </div>
  )
}

// ── Capsule meter: value against warn/fail on one scale (distance to breach) ──
export function CapsuleMeter({ value, rule, color, unit }: { value: number; rule: Rule; color: string; unit: string }) {
  const s = meterScale(value, rule)
  const N = 26, W = 240, gap = 3
  const w = (W - gap * (N - 1)) / N
  const filled = Math.round(s.fill * N)
  const mx = (f: number) => Math.min(W - 1, Math.max(1, f * W))
  return (
    <div>
      <svg viewBox="0 0 240 40" width="100%" role="img"
        aria-label={`${compact(value)}${unit}; warn ${compact(rule.warn)}${unit}, fail ${compact(rule.fail)}${unit}`}>
        {Array.from({ length: N }, (_, i) => (
          // A breach turns red in every pillar colour (the warn amber equals the Bow
          // accent): lower-is-better, the run past the fail line; higher, a value under it.
          <rect key={i} x={i * (w + gap)} y={6} width={w} height={28} rx={w / 2}
            fill={i >= filled ? TRACK
              : (rule.dir === "lower" && (i + 0.5) / N > s.fail) || (rule.dir === "higher" && value < rule.fail) ? FAIL : color}
            fillOpacity={i < filled ? 0.35 + 0.65 * ((i + 1) / Math.max(1, filled)) : 1} />
        ))}
        {[{ f: s.warn, c: WARN }, { f: s.fail, c: FAIL }].map(({ f, c }) => (
          <g key={c}>
            <line x1={mx(f)} x2={mx(f)} y1={1} y2={39} stroke="var(--background)" strokeWidth={5} strokeLinecap="round" />
            <line x1={mx(f)} x2={mx(f)} y1={1} y2={39} stroke={c} strokeWidth={2} strokeLinecap="round" />
          </g>
        ))}
      </svg>
      <div className="mono" style={{ ...caption, display: "flex", gap: 10, flexWrap: "wrap", marginTop: 4 }}>
        <span><span style={{ color: WARN }}>▍</span>warn {compact(rule.warn)}{unit}</span>
        <span><span style={{ color: FAIL }}>▍</span>fail {compact(rule.fail)}{unit}</span>
      </div>
    </div>
  )
}

// ── Segmented share bar: one metric's own per-share counts (never across metrics) ──
export function ShareBar({ levers, value, color }: { levers: NonNullable<FlatMetric["env"]["mitigation_levers"]>; value: number; color: string }) {
  const parts = levers.filter((l) => typeof l.count === "number" && l.count > 0) as { share: string; count: number }[]
  // Percent of the metric's own value; if the counted shares exceed it, of their sum.
  const counted = parts.reduce((a, b) => a + b.count, 0)
  const total = value >= counted && value > 0 ? value : counted
  const op = (i: number) => Math.max(0.25, 1 - i * 0.22)
  return (
    <div>
      <div style={{ display: "flex", gap: 4, height: 14 }} role="img" aria-label={parts.map((p) => `${p.share} ${p.count}`).join(", ")}>
        {parts.map((p, i) => (
          <span key={`${p.share}-${i}`} style={{ flex: p.count, borderRadius: 999, background: color, opacity: op(i) }} />
        ))}
      </div>
      <div style={{ marginTop: 8, display: "grid", gap: 4 }}>
        {parts.map((p, i) => (
          <div key={`${p.share}-${i}`} className="mono" style={{ ...caption, display: "flex", alignItems: "center", gap: 6 }}>
            <span aria-hidden style={{ width: 7, height: 7, borderRadius: "50%", background: color, opacity: op(i) }} />
            <span style={{ color: "var(--foreground)" }}>{p.share}</span>
            <span style={{ marginLeft: "auto" }}>{p.count}</span>
            <span style={{ width: 38, textAlign: "right" }}>{Math.round((p.count / total) * 100)}%</span>
          </div>
        ))}
        {total > counted && <div className="mono" style={caption}>{compact(total - counted)} not attributed to a share</div>}
      </div>
    </div>
  )
}
