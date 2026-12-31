import { useEffect, useLayoutEffect, useRef, useState } from "react"
import { Keyboard, Zap } from "lucide-react"
import { PILLARS, type PillarKey, type Reflex, type VersionStatus, type WIDPayload } from "@/types"
import { liveSimCounts, loadPayload, type FlatMetric } from "@/lib/data"
import { isPillarUnlocked, isProEntitled, reflexMetric, visibleAttention, visibleReflexes } from "@/lib/metrics"
import { activeMetrics, attachDetails } from "@/lib/metric-detail"
import { pillarAttentionCounts } from "@/lib/pillar-attention"
import { readShortcutsEnabled, resolveShortcut, writeShortcutsEnabled } from "@/lib/shortcuts"
import { fetchVersionStatus, resolveVersionStatus } from "@/lib/version"
import { isReportLocked, loadReportHtml, loadReportIndex, type ReportEntry } from "@/lib/reports"
import { useDojo } from "@/hooks/useDojo"
import { MetricDialog } from "@/components/MetricDialog"
import { NavIcon } from "@/components/NavIcon"
import { PillarGrid } from "@/components/PillarGrid"
import { PillarPage } from "@/components/PillarPage"
import { ProBanner } from "@/components/ProBanner"
import { ReflexPanel, type ReflexProps } from "@/components/ReflexList"
import { RivalSetting } from "@/components/RivalSetting"
import { RemediationPanel } from "@/components/RemediationPanel"
import { ReportsLog } from "@/components/ReportsLog"
import { ScoringRubric } from "@/components/ScoringRubric"
import { ShortcutsDialog } from "@/components/ShortcutsDialog"
import { UpdateBanner } from "@/components/UpdateBanner"
import { WeeklyAudit } from "@/components/WeeklyAudit"

type View = "overview" | PillarKey | "reports"
type Selection = { metric: FlatMetric; color: string; related?: FlatMetric[] }

/** Header strip: harnesses `samurai audit` reads session logs for (agentica_core/full_audit.py: Claude Code and Codex). Keys are agentica_core/platforms.json record_counts keys. */
export const HARNESS_CONFIG: { key: string; label: string; unit: string; color: string }[] = [
  { key: "claude", label: "Claude Code", unit: "sessions", color: "var(--brush)" },
  { key: "codex", label: "Codex CLI", unit: "tasks", color: "var(--arts)" },
]

/** The report files in public/reports/index.json, written by `samurai audit` and weekly_report.py. The hosted demo ships sample files in the same place. */
function LiveReports({ isPro }: { isPro: boolean }) {
  const [entries, setEntries] = useState<ReportEntry[] | null>(null)
  const [activeIdx, setActiveIdx] = useState(0)
  const [html, setHtml] = useState("")

  useEffect(() => { loadReportIndex().then(setEntries) }, [])

  // A locked (Free, older) report is never fetched.
  const file = isReportLocked(activeIdx, isPro) ? undefined : entries?.[activeIdx]?.file
  useEffect(() => {
    if (!file) return
    let live = true
    loadReportHtml(file)
      .then((h) => { if (live) setHtml(h) })
      .catch(() => { if (live) setHtml("<p>This report could not be loaded.</p>") })
    return () => { live = false }
  }, [file])

  if (entries === null) return <div className="mono" style={{ fontSize: "var(--text-label)", color: "var(--muted-foreground)" }}>Loading reports…</div>
  return <ReportsLog entries={entries} activeIdx={activeIdx} html={file ? html : ""} isPro={isPro} onSelect={setActiveIdx} />
}

const REPORT_TABS = [["audit", "Weekly Audit"], ["logs", "Report Log"], ["rubric", "Scoring Rubric"]] as const

function Reports({ payload, isDemo }: { payload: WIDPayload; isDemo: boolean }) {
  const [subTab, setSubTab] = useState<(typeof REPORT_TABS)[number][0]>("audit")

  return (
    <section className="page-enter">
      <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 20,
        paddingBottom: 16, borderBottom: "1px solid var(--line)" }}>
        <span aria-hidden style={{ fontSize: "1.6rem" }}>📜</span>
        <h2 style={{ fontSize: "var(--text-subhead)", margin: 0 }}>Reports</h2>
        <div role="group" aria-label="Report views" style={{ marginLeft: "auto", display: "flex", flexWrap: "wrap", gap: 6 }}>
          {REPORT_TABS.map(([key, label]) => (
            <button key={key} type="button" onClick={() => setSubTab(key)} className="mono" aria-pressed={subTab === key}
              style={{ padding: "6px 12px", borderRadius: "var(--corner-m)", cursor: "pointer", fontSize: "var(--text-caption)",
                background: subTab === key ? "var(--surface-2)" : "transparent",
                border: `1px solid ${subTab === key ? "var(--arts)" : "var(--line)"}`,
                color: subTab === key ? "var(--arts)" : "var(--muted-foreground)", transition: "color 0.15s, background-color 0.15s" }}>
              {label}
            </button>
          ))}
        </div>
      </div>

      {subTab === "audit" && <WeeklyAudit payload={payload} isDemo={isDemo} />}
      {subTab === "logs" && <>
        {isDemo && <ProBanner>Free keeps your latest report. Older reports are part of the paid version.</ProBanner>}
        <LiveReports isPro={isProEntitled(payload)} />
      </>}
      {subTab === "rubric" && <ScoringRubric payload={payload} />}
    </section>
  )
}

// ── App root ─────────────────────────────────────────────────────────────────
let versionRequest: Promise<VersionStatus | undefined> | undefined

/** Minutes after which the numbers on screen are called stale. The refresh runs about every 15 minutes. */
const STALE_AFTER_MIN = 120

const NAV: { key: View; label: string; accent: string }[] = [
  { key: "overview", label: "Bushido Overview", accent: "var(--overview)" },
  ...PILLARS.map((p) => ({ key: p.key as View, label: p.label, accent: p.accent })),
  { key: "reports", label: "Reports", accent: "var(--arts)" },
]

export default function App() {
  const [loaded, setPayload] = useState<WIDPayload | null>(null)
  const [liveVersion, setLiveVersion] = useState<VersionStatus>()
  const [loadedAt, setLoadedAt] = useState<number | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [view, setView] = useState<View>("overview")
  const [selected, setSelected] = useState<Selection | null>(null)
  const [dismissed, setDismissed] = useState<Set<string>>(new Set())
  const [helpOpen, setHelpOpen] = useState(false)
  const [shortcutsOn, setShortcutsOn] = useState(() => readShortcutsEnabled(localStorage))
  // Phone navigation drawer. The CSS that hides it applies only below 768px, so on a desktop this state does nothing.
  const [navOpen, setNavOpen] = useState(false)
  const navMenuBtn = useRef<HTMLButtonElement>(null)
  const navDrawer = useRef<HTMLElement>(null)
  const mainRef = useRef<HTMLElement>(null)
  const navWasOpen = useRef(false)
  const dojoProps = useDojo()
  const isDemo = typeof window !== "undefined" && (
    window.location.search.toLowerCase().includes("demo") ||
    window.location.hash.toLowerCase().includes("demo") ||
    window.location.pathname.toLowerCase().includes("demo")
  )

  // The hosted demo shows every pillar and marks the paid ones; an install always follows its own license.
  const payload = loaded && isDemo ? { ...loaded, license: { tier: "pro" as const } } : loaded

  // Every view starts at its top.
  useLayoutEffect(() => { window.scrollTo(0, 0) }, [view])

  useEffect(() => {
    if (isDemo) return
    let active = true
    versionRequest ??= fetchVersionStatus()
    void versionRequest.then((version) => { if (active) setLiveVersion(version) })
    return () => { active = false }
  }, [isDemo])

  useEffect(() => {
    const load = () => loadPayload().then((p) => { setPayload(p); setLoadedAt(Date.now()); setErr(null) }).catch((e) => setErr(String(e)))
    load()
    const id = setInterval(load, 60_000)
    return () => clearInterval(id)
  }, [])

  // Re-fetch after a repair finishes: the refresh takes about 3 s, so wait 4 s for the new payload.
  useEffect(() => {
    if (dojoProps.execStatus !== "done") return
    const t = setTimeout(() => {
      loadPayload().then((p) => { setPayload(p); setLoadedAt(Date.now()) }).catch(() => {})
    }, 4000)
    return () => clearTimeout(t)
  }, [dojoProps.execStatus])

  useEffect(() => {
    const mq = window.matchMedia("(max-width: 767px)")
    const on = () => { if (!mq.matches) setNavOpen(false) }
    mq.addEventListener("change", on)
    return () => mq.removeEventListener("change", on)
  }, [])

  // Focus moves into the drawer when it opens, and back to the menu button when it closes.
  useEffect(() => {
    if (navOpen) {
      navWasOpen.current = true
      // A hidden element cannot take focus, and the drawer starts hidden: retry each frame until it lands.
      let raf = 0
      let tries = 0
      const focusDrawer = () => {
        navDrawer.current?.querySelector<HTMLElement>("button")?.focus()
        if (!navDrawer.current?.contains(document.activeElement) && ++tries < 30) raf = requestAnimationFrame(focusDrawer)
      }
      raf = requestAnimationFrame(focusDrawer)
      const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setNavOpen(false) }
      document.addEventListener("keydown", onKey)
      return () => { cancelAnimationFrame(raf); document.removeEventListener("keydown", onKey) }
    }
    if (navWasOpen.current) { navWasOpen.current = false; navMenuBtn.current?.focus() }
  }, [navOpen])

  const closeHelp = () => {
    setHelpOpen(false)
    // Opened from the phone drawer, focus would return to a button that is now hidden: use the menu button instead.
    requestAnimationFrame(() => {
      if (navWasOpen.current) return
      const at = document.activeElement
      if (at === document.body || navDrawer.current?.contains(at)) navMenuBtn.current?.focus()
    })
  }

  // Keyboard shortcuts (lib/shortcuts). They navigate only. Re-registered on each render so the handler reads current state.
  useEffect(() => {
    const onShortcut = (e: KeyboardEvent) => {
      const target = e.target instanceof HTMLElement ? e.target : null
      const editable = !!target && (target.isContentEditable || target.matches("input:not([type=checkbox]), textarea, select"))
      const action = resolveShortcut({ key: e.key, ctrlKey: e.ctrlKey, metaKey: e.metaKey, altKey: e.altKey, repeat: e.repeat, editable, enabled: shortcutsOn })
      // Escape dismisses a tooltip that focus is holding open.
      if (e.key === "Escape" && target?.matches("[data-tip]")) target.blur()
      if (!action || !payload || e.defaultPrevented) return
      if (action.type === "help") {
        if (helpOpen) closeHelp()
        else if (!selected) setHelpOpen(true)
      } else if (helpOpen || selected) {
        return
      } else {
        setView(action.view)
        setNavOpen(false)
        // The focused control may belong to the old view: carry on from the new page, whose name is read out.
        requestAnimationFrame(() => mainRef.current?.focus({ preventScroll: true }))
      }
      e.preventDefault()
    }
    document.addEventListener("keydown", onShortcut)
    return () => document.removeEventListener("keydown", onShortcut)
  })

  if (err && !payload) return <div className="mono" style={{ color: "var(--sword)", padding: 40 }}>Failed to load wid_payload.json: {err}</div>
  if (!payload) return (
    <div className="app-shell" style={{ display: "flex", minHeight: "100vh", background: "var(--background)" }}>
      <aside className="glass sidebar-skeleton" style={{ width: 230 }} />
      <main className="app-main" style={{ flex: 1, padding: "2rem 2.5rem", minWidth: 0 }}>
        <div style={{ display: "grid", gap: 10 }}>
          {PILLARS.map((p) => <div key={p.key} className={`glass-${p.key}`} style={{ borderRadius: "var(--corner-l)", height: 84 }} />)}
        </div>
      </main>
    </div>
  )

  const go = (key: View) => { setView(key); setNavOpen(false) }
  const reflexProps: ReflexProps = {
    dismissed,
    onDismiss: (id: string) => setDismissed((prev) => new Set(prev).add(id)),
    onSelect: (r: Reflex) => { const hit = reflexMetric(payload, r); if (hit) setSelected(hit) },
    dojoProps,
    stuckReflexIds: new Set((payload.remediation_efficacy?.stuck_remediations ?? []).map((s) => s.reflex_id)),
    isDemo,
  }

  // Age when it was fetched: reading the clock here would make the render impure.
  const written = new Date(payload.timestamp).getTime()
  const ageMin = loadedAt == null || Number.isNaN(written) ? null : Math.round((loadedAt - written) / 60_000)
  // A static demo payload cannot go stale.
  const stale = !isDemo && ageMin != null && ageMin > STALE_AFTER_MIN

  const { live, sim } = liveSimCounts(Object.fromEntries(
    Object.entries(payload.pillars).filter(([pk]) => isPillarUnlocked(payload, pk as PillarKey)),
  ) as WIDPayload["pillars"])
  const critical = visibleReflexes(payload).filter((r) => r.tier === "CRITICAL" && !dismissed.has(r.id)).length
  const attention = pillarAttentionCounts({ needs_attention: visibleAttention(payload) })
  const isPaid = (key: View) => key !== "overview" && key !== "reports" && (isDemo ? key !== "sword" : !isPillarUnlocked(payload, key))
  const title = NAV.find((n) => n.key === view)?.label
  const selectedPillar = selected ? PILLARS.find((p) => p.accent === selected.color)?.key : undefined
  const coldStart = (payload.window?.records ?? 0) === 0

  return (
    <div style={{ background: "var(--background)", color: "var(--foreground)" }}>
      {isDemo && (
        <div className="demo-bar">
          <strong>Demo</strong>
          <span>Synthetic sample data. Nothing here was measured.</span>
          <a href="../">Back to site</a>
          <a href="https://jemakaib1.gumroad.com/l/sqwomh" target="_blank" rel="noopener noreferrer">Get Pro for $199</a>
        </div>
      )}
      <div className="app-shell" style={{ display: "flex", minHeight: "100vh" }}>
        <div className="mobile-topbar" inert={navOpen}>
          <button ref={navMenuBtn} type="button" className="mobile-menu-btn" onClick={() => setNavOpen((o) => !o)}
            aria-label="Open navigation menu" aria-expanded={navOpen} aria-controls="app-nav">
            <span aria-hidden="true">☰</span>
          </button>
          <span className="mono mobile-topbar-title">{title}</span>
        </div>
        <div className={`mobile-scrim${navOpen ? " open" : ""}`} onClick={() => setNavOpen(false)} aria-hidden="true" />
        <aside id="app-nav" ref={navDrawer} aria-label="Primary navigation" className={`glass app-sidebar${navOpen ? " open" : ""}`}
          style={{ width: 230, flexShrink: 0, padding: "1.5rem 1rem", display: "flex", flexDirection: "column", gap: 8, borderRadius: 0 }}>
          <div className="mono" style={{ fontSize: "var(--text-body)", letterSpacing: 2, color: "var(--sword)", marginBottom: 20, fontWeight: 700,
            paddingBottom: 14, borderBottom: "1px solid var(--line)" }}>⚔ ORDER&nbsp;SAMURAI</div>
          {NAV.map((n) => {
            const on = n.key === view
            const waiting = n.key === "overview" || n.key === "reports" ? 0 : attention[n.key].fail + attention[n.key].warn
            return (
              <button key={n.key} aria-current={on ? "page" : undefined} onClick={() => go(n.key)} className={on ? undefined : "nav-btn-inactive"}
                style={{ display: "flex", alignItems: "center", gap: 12, padding: "0.8rem 0.9rem", borderRadius: "var(--corner-m)", cursor: "pointer",
                  fontSize: "var(--text-body)", textAlign: "left", transition: "color 0.15s, background-color 0.15s",
                  background: on ? "var(--surface-2)" : "transparent",
                  border: "1px solid transparent", color: on ? "var(--foreground)" : "var(--muted-foreground)" }}>
                <NavIcon k={n.key} size={18} color={on ? n.accent : undefined} /> {n.label}
                {isPaid(n.key) && <span className="pro-tag">Pro</span>}
                {waiting > 0 && (
                  <span className="mono" style={{ marginLeft: "auto", fontSize: "var(--text-caption)", color: "var(--text-soft)" }}>
                    <span aria-hidden="true">{waiting}</span>
                    <span className="sr-only">{`${waiting} need${waiting === 1 ? "s" : ""} attention`}</span>
                  </span>
                )}
              </button>
            )
          })}
          <div style={{ marginTop: "auto", fontSize: "var(--text-caption)", color: "var(--muted-foreground)", lineHeight: 1.6,
            borderTop: "1px solid var(--line)", paddingTop: 14 }}>
            {critical > 0 && (
              <button onClick={() => go("overview")} className="mono"
                style={{ display: "flex", alignItems: "center", gap: 6, color: "var(--critical)", background: "var(--bad-bg)", border: "1px solid var(--critical)",
                  borderRadius: "var(--corner-m)", padding: "4px 8px", marginBottom: 8, cursor: "pointer", width: "100%" }}>
                <Zap size={12} aria-hidden /> {critical} critical
              </button>
            )}
            <button type="button" onClick={() => { setNavOpen(false); setHelpOpen(true) }} className="mono"
              style={{ display: "flex", alignItems: "center", gap: 6, width: "100%", cursor: "pointer", marginBottom: 10, padding: "4px 8px",
                borderRadius: "var(--corner-m)", textAlign: "left", color: "var(--muted-foreground)", background: "transparent", border: "1px solid var(--line)" }}>
              <Keyboard size={12} aria-hidden /> Keyboard shortcuts
            </button>
            {isDemo ? <div className="mono">{live} sample metrics</div>
              : coldStart ? <div className="mono">0 live · no sessions recorded yet</div>
              : <>
                <div className="mono" style={{ color: "var(--text-soft)" }}>{live} live</div>
                <div className="mono">{sim} simulated</div>
              </>}
            {!isDemo && <div className="mono" style={{ marginTop: 6, color: dojoProps.connected ? "var(--good)" : "var(--muted-foreground)" }}>
              {dojoProps.connected ? "● Controls connected" : "○ Controls offline"}
            </div>}
            <a href="mailto:support@agentica-llc.biz" className="mono" style={{ display: "block", marginTop: 8, textDecoration: "underline", textUnderlineOffset: 3, overflowWrap: "anywhere" }}>
              Report a bug: support@agentica-llc.biz
            </a>
          </div>
        </aside>

        <main className="scroll-fade-bottom app-main" style={{ flex: 1, padding: "2rem 2.5rem", overflow: "auto", minWidth: 0 }}
          ref={mainRef} tabIndex={-1} inert={navOpen} aria-label={title}>
          {stale && (
            <div className="mono" role="alert" style={{
              marginBottom: 16, padding: "11px 16px", borderRadius: "var(--corner-m)", border: "1px solid var(--sword)", background: "var(--bad-bg)",
              color: "var(--sword)", fontSize: "var(--text-label)", display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <span style={{ fontWeight: 700 }}>⚠ Stale data</span>
              <span style={{ color: "var(--text-strong)" }}>
                Dashboard last refreshed {ageMin < 1440 ? `${Math.round(ageMin / 60)}h` : `${Math.round(ageMin / 1440)}d`} ago.
                The refresh may have stopped, so the metrics below may be out of date.
              </span>
            </div>
          )}
          <UpdateBanner version={resolveVersionStatus(liveVersion, payload.version)} isDemo={isDemo} />
          <header style={{ display: "flex", alignItems: "baseline", gap: "6px 20px", marginBottom: 14, flexWrap: "wrap",
            borderBottom: "1px solid var(--line)", paddingBottom: 12 }}>
            {/* For screen readers: the sidebar and each page's own heading already say where you are. */}
            <h1 className="sr-only">Order Samurai · {title}</h1>
            <span className="mono" style={{ display: "inline-flex", flexWrap: "wrap", gap: "2px 16px", fontSize: "var(--text-caption)", color: "var(--muted-foreground)" }}>
              {HARNESS_CONFIG.map((h) => (
                <span key={h.key}>{h.label} · <span style={{ color: "var(--text-soft)" }}>{payload.record_counts?.[h.key] ?? 0}</span> {h.unit}</span>
              ))}
            </span>
            <span className="mono" style={{ marginLeft: "auto", fontSize: "var(--text-caption)", padding: "3px 9px", borderRadius: "var(--corner-s)",
              border: `1px solid ${stale ? "var(--sword)" : "var(--card-border)"}`, color: stale ? "var(--sword)" : "var(--muted-foreground)" }}>
              {`Last ${payload.window?.days ?? 7} days`}{!isDemo && ageMin != null && ` · ${ageMin < 2 ? "just updated" : ageMin < 60 ? `${ageMin}m ago` : `${Math.round(ageMin / 60)}h ago`}`}
            </span>
          </header>

          <div key={view}>
            {view === "overview" && <Overview payload={payload} onSelect={setView} reflexProps={reflexProps} isDemo={isDemo} />}
            {view === "reports" && <Reports payload={payload} isDemo={isDemo} />}
            {view !== "overview" && view !== "reports" && <>
              {isDemo && view !== "sword" && <ProBanner>{`${title} is part of the paid version. The demo shows all of it, with sample data.`}</ProBanner>}
              <PillarPage payload={payload} pk={view} onSelectMetric={setSelected} />
            </>}
          </div>
        </main>
      </div>

      {selected && (
        <MetricDialog metric={selected.metric} pk={selectedPillar} color={selected.color}
          related={selected.related ?? (selectedPillar && attachDetails(activeMetrics(payload.pillars, selectedPillar), selectedPillar).related.get(selected.metric.key))}
          onClose={() => setSelected(null)} />
      )}
      {helpOpen && <ShortcutsDialog onClose={closeHelp} enabled={shortcutsOn}
        onEnabledChange={(on) => { writeShortcutsEnabled(localStorage, on); setShortcutsOn(on) }} />}
    </div>
  )
}

// ── Overview page ─────────────────────────────────────────────────────────────
function Overview({ payload, onSelect, reflexProps, isDemo }: { payload: WIDPayload; onSelect: (v: View) => void; reflexProps: ReflexProps; isDemo: boolean }) {
  return (
    <section className="page-enter">
      <ReflexPanel reflexes={visibleReflexes(payload)} na={visibleAttention(payload)} {...reflexProps} />
      {!isDemo && <RivalSetting />}
      <PillarGrid payload={payload} onSelect={onSelect} isDemo={isDemo} />
      {isProEntitled(payload) ? (
        <div style={{ marginTop: 28 }}>
          {isDemo && <ProBanner>Repair history is part of the paid version.</ProBanner>}
          <RemediationPanel eff={payload.remediation_efficacy} />
        </div>
      ) : (
        <p className="pro-line">
          Repair history is part of Pro.{" "}
          <a href="https://jemakaib1.gumroad.com/l/sqwomh" target="_blank" rel="noopener noreferrer">Get Pro for $199, one time</a>
        </p>
      )}
    </section>
  )
}
