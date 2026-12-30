export const TREND_COLOR: Record<string, string> = {
  up: "var(--good)",
  down: "var(--sword)",
  neutral: "var(--muted-foreground)",
}

export const TREND_ARROW: Record<string, string> = {
  up: "\u25b2",
  down: "\u25bc",
  neutral: "\u25ac",
}

export const trendColor = (trend: string) => TREND_COLOR[trend] ?? TREND_COLOR.neutral
export const trendArrow = (trend: string) => TREND_ARROW[trend] ?? TREND_ARROW.neutral

/** A colour at `pct` percent opacity. Works on tokens, where appending a hex alpha to `var(--x)` is invalid CSS. */
export const tint = (color: string, pct: number) => `color-mix(in srgb, ${color} ${pct}%, transparent)`
