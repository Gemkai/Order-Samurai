import { tint } from "@/components/helper-values"
import type { CSSProperties } from "react"
import { PILLARS, type PillarKey, type PillarMeta, type WIDPayload } from "@/types"
import { derivePillarRows, type PillarRowState } from "@/lib/pillar-row"
import { NavIcon, type GlyphKey } from "@/components/NavIcon"

const CHIP_COLOR: Record<PillarRowState["chip"]["label"], string> = {
  PASS: "var(--good)", HIGH: "var(--warn)", CRITICAL: "var(--critical)", UNGRADED: "var(--muted-foreground)",
}
const caption: CSSProperties = { fontSize: "var(--text-caption)" }

function PillarRow({ meta, row, paid, onSelect }: { meta: PillarMeta; row: PillarRowState; paid: boolean; onSelect: (v: PillarKey) => void }) {
  const chipColor = CHIP_COLOR[row.chip.label]
  return (
    <div
      className={`glass-${row.key} pillar-row`}
      data-pillar-row={row.key}
      data-worst-pillar={row.isWorst ? "true" : undefined}
      style={{
        display: "flex", flexWrap: "wrap", alignItems: "center", gap: "10px 16px",
        borderRadius: "var(--corner-l)", padding: "12px 16px",
        ...(row.isWorst ? { animation: "card-alert-pulse 1.4s ease-out 0.8s 1 forwards", "--pulse-color": tint(meta.accent, 40) } as CSSProperties : {}),
      }}
    >
      {/* Everything left of the chevron shares one .pillar-row-summary group (index.css): zero flex basis above the
          mobile breakpoint, full width below it. */}
      <span data-pillar-summary={row.key} className="pillar-row-summary">
      <span style={{ display: "inline-flex", alignItems: "center", gap: 10, minWidth: "min(170px, 100%)" }}>
        <NavIcon k={row.key as GlyphKey} size={22} color={meta.accent} />
        <span>
          <span className="mono" style={{ display: "block", ...caption, color: "var(--muted-foreground)" }}>{row.category}</span>
          <span className="mono" style={{ display: "block", fontSize: "var(--text-label)", fontWeight: 700, whiteSpace: "nowrap", color: meta.accent }}>Way of the {row.label}{paid && !row.locked && <span className="pro-tag" style={{ marginLeft: 8, padding: "1px 6px" }}>Pro</span>}</span>
        </span>
      </span>

      {row.locked ? <>
        <span style={{ justifySelf: "start" }}><span className="pro-tag">Pro</span></span>
        <span className="pillar-row-bluf" style={{ gridColumn: "auto", fontSize: "var(--text-label)", color: "var(--text-soft)" }}>{row.bluf}</span>
      </> : <>
      <span className="mono" data-pillar-chip={row.key}
        style={{ ...caption, justifySelf: "start", fontWeight: 700, color: chipColor, padding: "3px 9px", borderRadius: "var(--corner-s)",
          border: row.chip.kind === "ungraded" ? `1px dashed ${chipColor}` : `1px solid ${tint(chipColor, 40)}`,
          background: row.chip.kind === "ungraded" ? "transparent" : "var(--surface-1)" }}>
        {row.chip.label}
      </span>

      <span className="pillar-row-hero" style={{ display: "inline-flex", flexWrap: "wrap", alignItems: "baseline", gap: "2px 10px", minWidth: 0 }}>
        <span className="mono" data-pillar-hero={row.key}
          title={row.hero.state === "uncalibrated" ? "Uncalibrated reading, awaiting real data" : row.hero.state === "unavailable" ? "No reading in this view" : undefined}
          style={{ fontSize: "1.4rem", fontWeight: 700, lineHeight: 1,
            color: row.hero.state === "value" ? "var(--foreground)" : "var(--muted-foreground)",
            fontStyle: row.hero.state === "uncalibrated" ? "italic" : undefined }}>
          {row.hero.text}
        </span>
        {row.heroLabel && <span style={{ ...caption, color: "var(--muted-foreground)" }}>{row.heroLabel}</span>}
        {row.estimate && <span className="estimate-mark">ESTIMATE</span>}
      </span>

      <span className="mono" style={{ ...caption, display: "inline-flex", gap: 10, color: "var(--text-soft)" }}>
        <span><span data-pillar-count="fail" style={{ fontWeight: 700, color: row.counts.fail ? "var(--critical)" : undefined }}>{row.counts.fail}</span> fail</span>
        <span><span data-pillar-count="warn" style={{ fontWeight: 700, color: row.counts.warn ? "var(--warn)" : undefined }}>{row.counts.warn}</span> warn</span>
      </span>

      <span className="pillar-row-bluf" data-pillar-bluf={row.key} style={{ fontSize: "var(--text-label)", lineHeight: 1.45, color: "var(--text-strong)" }}>{row.bluf}</span>
      </>}
      </span>

      <button type="button" className="mono pillar-row-control" data-pillar-nav={row.key}
        aria-label={`Open the ${row.label} pillar page${paid ? ", part of Pro" : ""}`}
        onClick={() => onSelect(row.key)}
        style={{ ...caption, marginLeft: "auto", padding: "4px 10px", borderRadius: "var(--corner-s)", cursor: "pointer", color: "var(--text-soft)",
          background: "transparent", border: "1px solid var(--line)" }}>
        <span aria-hidden="true">›</span>
      </button>
    </div>
  )
}

/** The four compact pillar rows of the Overview. Only the chevron navigates. */
export function PillarGrid({ payload, onSelect, isDemo = false }: { payload: WIDPayload; isDemo?: boolean; onSelect: (v: PillarKey) => void }) {
  return (
    <div style={{ display: "grid", gap: 10 }}>
      {derivePillarRows(payload).map((row, i) => <PillarRow key={row.key} meta={PILLARS[i]} row={row} paid={row.locked || (isDemo && row.key !== "sword")} onSelect={onSelect} />)}
    </div>
  )
}
