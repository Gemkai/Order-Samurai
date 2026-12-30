import { X } from "lucide-react"
import { SHORTCUTS } from "@/lib/shortcuts"
import { useModal } from "@/hooks/useModal"

/** The keyboard shortcuts, listed from the same table the key handler reads. */
export function ShortcutsDialog({ onClose, enabled, onEnabledChange }: {
  onClose: () => void; enabled: boolean; onEnabledChange: (on: boolean) => void
}) {
  const modal = useModal(onClose)
  return (
    <dialog {...modal} aria-label="Keyboard shortcuts">
      <div className="modal-body">
        <button type="button" className="modal-close" aria-label="Close" onClick={onClose}><X size={18} aria-hidden /></button>
      <h2 style={{ margin: "0 0 14px", fontSize: "var(--text-base)" }}>Keyboard shortcuts</h2>
      <dl style={{ display: "grid", gridTemplateColumns: "auto 1fr", alignItems: "center", gap: "10px 14px", margin: 0, fontSize: "var(--text-body)" }}>
        {SHORTCUTS.map((s) => (
          <div key={s.key} style={{ display: "contents" }}>
            <dt><kbd>{s.key}</kbd></dt>
            <dd style={{ margin: 0 }}>{s.label}</dd>
          </div>
        ))}
      </dl>
      <label style={{ display: "flex", alignItems: "center", gap: 10, minHeight: 44, marginTop: 12, fontSize: "var(--text-body)", cursor: "pointer" }}>
        <input type="checkbox" checked={enabled} onChange={(e) => onEnabledChange(e.target.checked)}
          style={{ width: 18, height: 18, flexShrink: 0, accentColor: "var(--action)" }} />
        Use these shortcuts
      </label>
      <p style={{ margin: "4px 0 0", fontSize: "var(--text-caption)", color: "var(--muted-foreground)", lineHeight: 1.5 }}>
        Shortcuts only move around the page. They never run a repair, and they are off while you type.
      </p>
      </div>
    </dialog>
  )
}
