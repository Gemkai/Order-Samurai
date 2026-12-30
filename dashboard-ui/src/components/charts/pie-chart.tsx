import { useState } from "react"
import { arc, pie, type PieArcDatum } from "d3-shape"

export interface PieData {
  label: string
  /** Slice size relative to the total of all slices. */
  value: number
  color: string
}

/** How far a hovered slice moves outward; also the padding that keeps it inside the box. */
const HOVER_OFFSET = 10

/** Donut chart. Decorative for assistive tech: the legend beside it carries the labels and the controls. */
export function PieChart({ data, size, innerRadius, padAngle = 0, cornerRadius = 0, onSelect }: {
  data: PieData[]
  size: number
  innerRadius: number
  padAngle?: number
  cornerRadius?: number
  onSelect?: (label: string) => void
}) {
  const [hovered, setHovered] = useState<number | null>(null)
  const slices = pie<PieData>().value((d) => d.value).startAngle(-Math.PI / 2).endAngle((3 * Math.PI) / 2).padAngle(padAngle).sort(null)(data)
  const path = arc<PieArcDatum<PieData>>().innerRadius(innerRadius).outerRadius(size / 2 - HOVER_OFFSET).cornerRadius(cornerRadius)
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox={`${-size / 2} ${-size / 2} ${size} ${size}`} style={{ flexShrink: 0 }}>
      {slices.map((s, i) => {
        // 0 radians is 12 o'clock and angles run clockwise, so outward is (sin, -cos).
        const mid = (s.startAngle + s.endAngle) / 2
        const d = path(s) ?? ""
        return (
          <g key={s.data.label}>
            <path d={d} fill={s.data.color} pointerEvents="none"
              style={{
                opacity: hovered !== null && hovered !== i ? 0.4 : 1,
                transform: hovered === i ? `translate(${Math.sin(mid) * HOVER_OFFSET}px, ${-Math.cos(mid) * HOVER_OFFSET}px)` : "none",
                transition: "transform 0.18s ease-out, opacity 0.15s ease-out",
              }} />
            {/* The hit area stays put, so a slice moving away cannot end its own hover. */}
            <path d={d} fill="transparent" style={onSelect ? { cursor: "pointer" } : undefined}
              onMouseEnter={() => setHovered(i)} onMouseLeave={() => setHovered(null)}
              onClick={onSelect ? () => onSelect(s.data.label) : undefined} />
          </g>
        )
      })}
    </svg>
  )
}
