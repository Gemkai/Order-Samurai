/** Opaque tint: these cards sit on top of the stack behind them, which must not show through. */
const onPanel = (color: string, pct: number) => `color-mix(in srgb, ${color} ${pct}%, var(--popover))`

export const REFLEX_TIER: Record<string, { color: string; bg: string }> = {
  CRITICAL: { color: "var(--critical)", bg: onPanel("var(--critical)", 9) },
  HIGH: { color: "var(--attention)", bg: onPanel("var(--attention)", 8) },
  MEDIUM: { color: "var(--warn)", bg: onPanel("var(--warn)", 7) },
  LOW: { color: "var(--muted-foreground)", bg: onPanel("var(--foreground)", 4) },
  INFO: { color: "var(--muted-foreground)", bg: onPanel("var(--foreground)", 4) },
}
