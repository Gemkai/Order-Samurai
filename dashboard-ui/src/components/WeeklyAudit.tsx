import type { ComponentType, ReactNode, SVGProps } from "react"
import { ProBanner } from "@/components/ProBanner"
import { IconArmor, IconFan, IconKatana, IconShuriken } from "@/components/SamuraiIcons"
import {
  actionsInOrder, fmtReading, tally, weekLabel, weeklyAudit,
  type AuditPillar, type Finding, type FindingStatus, type Tally, type WeekPoint,
} from "@/lib/weekly-audit"
import type { PillarKey, WIDPayload } from "@/types"

type Icon = ComponentType<SVGProps<SVGSVGElement> & { size?: number }>
const ICONS: Record<PillarKey, Icon> = { bow: IconShuriken, sword: IconKatana, brush: IconFan, arts: IconArmor }
const STATUS_CLASS: Record<FindingStatus, string> = { FAIL: "bad", WARN: "warn", OK: "good" }
const STATUSES: FindingStatus[] = ["FAIL", "WARN", "OK"]

function Pill({ cls, children }: { cls: string; children: ReactNode }) {
  return <span className={`audit-pill ${cls}`}>{children}</span>
}
const StatusChips = ({ t }: { t: Tally }) => <>{STATUSES.filter((s) => t[s]).map((s) => <Pill key={s} cls={STATUS_CLASS[s]}>{`${t[s]} ${s}`}</Pill>)}</>

/* Charts are inline SVG. W matches the narrowest card, so the 12px labels are never scaled below 11px. */
const W = 260, H = 124
const clamp01 = (n: number) => Math.min(1, Math.max(0, n))
const f1 = (n: number) => n.toFixed(1)
const COLOR: Record<FindingStatus, string> = { FAIL: "var(--bad)", WARN: "var(--warn)", OK: "var(--good)" }
const limitsOf = (f: Finding) => (f.rule ? (["warn", "fail"] as const).map((k) => ({ k, v: f.rule![k] })) : [])
const topOf = (f: Finding, values: number[]) => Math.max(1e-9, ...values.map(Math.abs), ...limitsOf(f).map((l) => Math.abs(l.v))) * 1.12

function Trend({ f, points }: { f: Finding; points: WeekPoint[] }) {
  const x0 = 42, x1 = W - (f.rule ? 44 : 8), y0 = 16, y1 = H - 22, max = topOf(f, points.map((p) => p.value))
  const x = (i: number) => x0 + (x1 - x0) * (i / (points.length - 1)), y = (v: number) => y1 - (y1 - y0) * clamp01(v / max)
  const line = points.map((p, i) => `${f1(x(i))},${f1(y(p.value))}`).join("L"), color = COLOR[f.status]
  // Bottom-most limit first; a label sits level with its line and moves up when the two are close.
  const limits = limitsOf(f).map((l) => ({ ...l, y: y(l.v), ly: y(l.v) + 4 })).sort((a, b) => b.y - a.y)
  if (limits.length === 2) limits[1].ly = Math.min(limits[1].ly, limits[0].ly - 13)
  const first = points[0], last = points[points.length - 1]
  return (
    <figure className="audit-trend">
      <svg className="audit-viz" viewBox={`0 0 ${W} ${H}`} role="img"
        aria-label={`${f.name} by week: ${fmtReading(first.value)} on ${weekLabel(first.label)}, ${fmtReading(last.value)} on ${weekLabel(last.label)}`}>
        {[0, 0.5, 1].map((t) => { const gy = y0 + (y1 - y0) * t; return <g key={t}>
          <line className="grid" x1={x0} y1={f1(gy)} x2={x1} y2={f1(gy)} />
          <text x={x0 - 4} y={f1(gy + 4)} textAnchor="end">{fmtReading(max - max * t)}</text>
        </g> })}
        <path d={`M${line}L${x1},${y1}L${x0},${y1}Z`} fill={color} fillOpacity={0.14} />
        <path d={`M${line}`} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        {points.map((p, i) => { const end = i === points.length - 1; return <g key={p.label}>
          <circle cx={f1(x(i))} cy={f1(y(p.value))} r={end ? 5 : 3.5} fill={end ? color : "var(--background)"} stroke={color} strokeWidth={2}>
            <title>{`${weekLabel(p.label)}: ${fmtReading(p.value)}`}</title></circle>
          {(i === 0 || end) && <text x={f1(x(i))} y={H - 5} textAnchor={end ? "end" : "start"}>{weekLabel(p.label)}</text>}
        </g> })}
        {limits.map((l) => <g key={l.k}>
          <line className={`thr-line thr-${l.k}`} x1={x0} y1={f1(l.y)} x2={x1} y2={f1(l.y)} />
          <text className="thr-text" x={x1 + 9} y={f1(l.ly)}>{l.k}</text>
        </g>)}
      </svg>
      <figcaption>{`One reading a week${f.unit === "per session" ? ", per session" : ""}`}</figcaption>
    </figure>
  )
}

/** Until a metric has two finished weeks, its reading against its limits. */
function Gauge({ f }: { f: Finding }) {
  const max = topOf(f, [f.reading]), cx = W / 2, cy = H - 20, r = 72
  const at = (u: number, rr: number) => { const a = Math.PI * (1 - clamp01(u)); return [cx + rr * Math.cos(a), cy - rr * Math.sin(a)] }
  const arc = (u: number) => { const [ax, ay] = at(0, r), [bx, by] = at(u, r); return `M${f1(ax)},${f1(ay)}A${r},${r} 0 0 1 ${f1(bx)},${f1(by)}` }
  return (
    <svg className="audit-viz" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${f.name}: ${f.display}${f.unit === "%" ? "%" : ""}. ${f.headline}.`}>
      <path d={arc(1)} fill="none" stroke="var(--chart-grid)" strokeWidth={10} strokeLinecap="round" />
      {f.reading !== 0 && <path d={arc(Math.abs(f.reading) / max)} fill="none" stroke={COLOR[f.status]} strokeWidth={10} strokeLinecap="round" />}
      {limitsOf(f).map(({ k, v }) => {
        const [ax, ay] = at(v / max, r - 9), [bx, by] = at(v / max, r + 9), [lx, ly] = at(v / max, r + 18)
        return <g key={k}><line className={`thr-line thr-${k}`} x1={f1(ax)} y1={f1(ay)} x2={f1(bx)} y2={f1(by)} />
          <text className="thr-text" x={f1(lx)} y={f1(ly)} textAnchor="middle">{k}</text></g>
      })}
      <text x={cx} y={cy - 8} textAnchor="middle" style={{ fontSize: 22, fill: COLOR[f.status], fontWeight: 600 }}>{f.display}</text>
      <text x={cx} y={cy + 14} textAnchor="middle">{f.rule ? `${f.rule.dir} is better` : ""}</text>
    </svg>
  )
}

function Card({ f }: { f: Finding }) {
  const suffix = f.unit === "%" ? "%" : ""
  return (
    <article id={f.id} tabIndex={-1} className={`audit-card ${STATUS_CLASS[f.status]}`} aria-label={`${f.name} finding`}>
      <div className="audit-card-top">
        <Pill cls={STATUS_CLASS[f.status]}>{f.status}</Pill>
        {f.needsHuman && <Pill cls="warn">needs you</Pill>}
      </div>
      <h4>{f.name}</h4>
      <div className="audit-value mono"><span className="v">{f.display}{suffix}</span>{f.unit === "per session" && <span className="u">{f.unit}</span>}</div>
      <p className="audit-headline">{f.headline}. {f.change}</p>
      {f.points.length >= 2 ? <Trend f={f} points={f.points} /> : f.rule && <Gauge f={f} />}
      {f.status !== "OK" && f.fix && <p className="audit-recommendation"><b>Next step:</b> {f.fix}</p>}
      <details className="audit-more">
        <summary>What it measures and the readings</summary>
        <div className="audit-more-body">
          {f.what && <p>{f.what}</p>}
          {f.rule && <p>{`Limits: warn ${fmtReading(f.rule.warn)}${suffix}, fail ${fmtReading(f.rule.fail)}${suffix}${f.unit === "per session" ? " per session" : ""}. ${f.rule.dir === "lower" ? "Lower" : "Higher"} is better.`}</p>}
          {f.points.length >= 2 && <table><thead><tr><th scope="col">Week of</th><th scope="col">Reading</th></tr></thead>
            <tbody>{f.points.map((p) => <tr key={p.label}><td>{weekLabel(p.label)}</td><td>{fmtReading(p.value)}{suffix}</td></tr>)}</tbody></table>}
        </div>
      </details>
    </article>
  )
}

function PillarSection({ p, isDemo }: { p: AuditPillar; isDemo: boolean }) {
  const PillarIcon = ICONS[p.key]
  return (
    <section id={`audit-pillar-${p.key}`} className="audit-pillar" aria-label={`${p.label} pillar`}>
      <div className={`audit-pillar-head glass-${p.key}`}>
        <PillarIcon size={28} style={{ color: p.accent, flexShrink: 0 }} aria-hidden="true" />
        <h3 style={{ color: p.accent }}>{p.label}</h3><small>{p.category}</small>
        <div className="audit-chips">{p.unlocked ? <StatusChips t={tally(p.findings)} /> : <span className="pro-tag">Pro</span>}</div>
      </div>
      <div className="audit-pillar-body">
        {isDemo && p.key !== "sword" && <ProBanner>{`${p.label} findings are part of the paid version.`}</ProBanner>}
        {!p.unlocked && <p className="audit-none">{`${p.label} findings are part of Pro.`}{" "}
          <a href="https://jemakaib1.gumroad.com/l/sqwomh" target="_blank" rel="noopener noreferrer">Get Pro for $199, one time</a></p>}
        {p.unlocked && p.findings.length === 0 && <p className="audit-none">No graded readings yet. They appear as agent sessions are recorded.</p>}
        <div className="audit-cards">{p.findings.map((f) => <Card key={f.id} f={f} />)}</div>
      </div>
    </section>
  )
}

export function WeeklyAudit({ payload, isDemo = false }: { payload: WIDPayload; isDemo?: boolean }) {
  const pillars = weeklyAudit(payload), open = pillars.filter((p) => p.unlocked), actions = actionsInOrder(pillars)
  const findings = open.flatMap((p) => p.findings), days = payload.window?.days ?? 7
  const period = days === 7 ? "This week" : `Last ${days} days`
  const records = payload.window?.records ?? 0
  const end = new Date(payload.timestamp), start = new Date(end.getTime() - days * 86_400_000)
  const day = (d: Date) => (Number.isNaN(d.getTime()) ? "unknown" : weekLabel(d.toISOString()))
  return (
    <div className="audit">
      <header className="audit-hud glass">
        <h3>Weekly Audit</h3>
        <div className="audit-meta mono">
          <span>{isDemo ? "sample data" : "this machine"}</span>
          <span><b>{`${day(start)} to ${day(end)}`}</b></span>
          <span><b>{records.toLocaleString("en-US")}</b> records</span>
        </div>
      </header>

      <section className="audit-verdict-strip glass" aria-label={period}>
        <div className="audit-tally"><h3>{period}</h3><span className="t-lbl">{`${findings.length} findings`}</span><StatusChips t={tally(findings)} /></div>
        <nav className="audit-scoreboard" aria-label="Pillar scoreboard">{pillars.map((p) => {
          const PillarIcon = ICONS[p.key]
          return <a key={p.key} href={`#audit-pillar-${p.key}`} className={`audit-score glass-${p.key}`}
            onClick={(e) => { e.preventDefault(); document.getElementById(`audit-pillar-${p.key}`)?.scrollIntoView({ block: "start" }) }}>
            <PillarIcon size={20} style={{ color: p.accent }} aria-hidden="true" />
            <span className="s-name" style={{ color: p.accent }}>{p.label}</span>
            <span className="s-chips">{p.unlocked ? <StatusChips t={tally(p.findings)} /> : <span className="pro-tag">Pro</span>}</span>
          </a>
        })}</nav>
      </section>

      <section className="audit-exec glass" aria-label="Actions, in order">
        <div className="audit-sec-title"><h3>Actions, in order</h3><span className="audit-rule" /></div>
        {actions.length === 0 ? <p className="audit-none">Nothing needs action.</p>
          : <ol className="audit-remed">{actions.map((f, i) => (
            <li key={f.id}><span className="n mono">{String(i + 1).padStart(2, "0")}</span>
              <div><b>{f.name}</b>{`: ${f.display}${f.unit === "%" ? "%" : f.unit ? ` ${f.unit}` : ""}. ${f.headline}.`}
                <span className="audit-act-meta">{f.command && <code className="audit-cmd">{f.command}</code>}
                  <Pill cls={`pillar-${f.pillar}`}>{f.pillar}</Pill></span></div>
              <Pill cls={STATUS_CLASS[f.status]}>{f.status}</Pill>
            </li>))}</ol>}
      </section>

      {pillars.map((p) => <PillarSection key={p.key} p={p} isDemo={isDemo} />)}

      <p className="audit-source">Built by fixed rules from this dashboard's metrics, their limits and their weekly readings. No AI model writes or reviews it.</p>
    </div>
  )
}
