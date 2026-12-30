// Keyboard shortcuts: one table, read by the key handler and by the on-screen help.
// They only move around the page. Nothing here runs a repair.
import { PILLARS, type PillarKey } from "@/types"

export type ShortcutView = "overview" | PillarKey | "reports"
export type ShortcutAction = { type: "view"; view: ShortcutView } | { type: "help" }
export interface ShortcutKey { key: string; ctrlKey: boolean; metaKey: boolean; altKey: boolean; repeat?: boolean; editable: boolean; enabled?: boolean }
export type ShortcutStore = Pick<Storage, "getItem" | "setItem">

export const SHORTCUTS: readonly { key: string; label: string; action: ShortcutAction }[] = [
  { key: "1", label: "Bushido Overview", action: { type: "view", view: "overview" } },
  ...PILLARS.map((p, i) => ({ key: String(i + 2), label: `${p.label} pillar`, action: { type: "view", view: p.key } as const })),
  { key: String(PILLARS.length + 2), label: "Reports", action: { type: "view", view: "reports" } },
  { key: "?", label: "Show or hide this list", action: { type: "help" } },
]

// Single-key shortcuts must be possible to turn off (WCAG 2.1.4). Storage can throw in private mode: that reads as on.
const ENABLED_KEY = "dashboard-shortcuts"
export function readShortcutsEnabled(store: ShortcutStore): boolean {
  try { return store.getItem(ENABLED_KEY) !== "off" } catch { return true }
}
export function writeShortcutsEnabled(store: ShortcutStore, on: boolean): void {
  try { store.setItem(ENABLED_KEY, on ? "on" : "off") } catch { /* the choice lasts until the page is reloaded */ }
}

export function resolveShortcut(e: ShortcutKey): ShortcutAction | null {
  if (e.enabled === false || e.editable || e.ctrlKey || e.metaKey || e.altKey) return null
  const action = SHORTCUTS.find((s) => s.key === e.key.toLowerCase())?.action ?? null
  // A held key must not flicker the help list open and shut.
  return e.repeat && action?.type === "help" ? null : action
}
