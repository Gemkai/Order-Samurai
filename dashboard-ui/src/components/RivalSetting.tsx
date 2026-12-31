import { useEffect, useRef, useState, type CSSProperties } from "react"
import {
  loadRival, rivalChoices, rivalLabel, rivalNotice, rivalProblem, saveRival,
  type RivalFetcher, type RivalStatus,
} from "@/lib/rival"

export interface RivalSettingViewProps {
  status: RivalStatus
  panel: boolean
  choice: string
  error: string
  pending: boolean
  onOpen: () => void
  onCancel: () => void
  onChoose: (id: string) => void
  onAgree: () => void
  onTurnOff: () => void
}

const shell: CSSProperties = {
  display: "flex", flexDirection: "column", gap: 12, marginBottom: 28, padding: "14px 18px",
  borderRadius: "var(--corner-l)", fontSize: "var(--text-body)", lineHeight: 1.5, color: "var(--text-strong)",
}
const row: CSSProperties = { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }
const line: CSSProperties = { ...row, margin: 0, flex: "1 1 220px", minWidth: 0, overflowWrap: "anywhere" }
const textStyle: CSSProperties = { margin: 0, maxWidth: "72ch", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }

// Called while rendering, so the tests can walk the element tree without a browser.
function actionButton(label: string, onClick: () => void, disabled: boolean, primary = false) {
  return (
    <button type="button" disabled={disabled} onClick={() => { if (!disabled) onClick() }} style={{
      minHeight: 44, minWidth: 44, padding: "0 16px", borderRadius: "var(--corner-m)",
      border: `1px solid ${primary ? "var(--action-border)" : "var(--line-strong)"}`,
      background: primary ? "var(--action)" : "transparent",
      color: primary ? "var(--background)" : "var(--text-strong)",
      fontSize: "var(--text-caption)", fontWeight: 600,
      cursor: disabled ? "default" : "pointer", opacity: disabled ? 0.55 : 1,
    }}>{label}</button>
  )
}

function message(kind: "warn" | "bad", label: string, text: string) {
  return (
    <p role={kind === "bad" ? "alert" : undefined} style={{ ...row, margin: 0, color: `var(--${kind})` }}>
      <span className={`audit-pill ${kind}`}>{label}</span>
      <span style={{ overflowWrap: "anywhere" }}>{text}</span>
    </p>
  )
}

/** Every state of the rival control. The parent owns loading and saving. */
export function RivalSettingView({ status, panel, choice, error, pending, onOpen, onCancel, onChoose, onAgree, onTurnOff }: RivalSettingViewProps) {
  if (!status.pro) {
    return (
      <section aria-label="Rival" className="glass" style={shell}>
        <p style={line}>Pro adds a rival: a second AI from another company that tries to refute each finding.</p>
      </section>
    )
  }
  const on = status.setting !== "off"
  const notice = rivalNotice(status, choice)
  const problem = panel ? rivalProblem(status, choice) : on ? rivalProblem(status, status.setting) : ""
  return (
    <section aria-label="Rival" aria-busy={pending} className="glass" style={shell}>
      <div style={row}>
        <p style={line}>
          <span className={on ? "audit-pill good" : "audit-pill"}>{on ? "On" : "Off"}</span>
          <span>{on ? `Rival on: ${rivalLabel(status)}` : "A second AI from another company can try to refute each finding."}</span>
        </p>
        <div style={{ ...row, flexWrap: "nowrap" }}>
          {on && actionButton("Turn off", onTurnOff, pending)}
          {!panel && (on ? actionButton("Change...", onOpen, pending) : actionButton("Turn on...", onOpen, pending, true))}
        </div>
      </div>
      {panel && (
        <fieldset disabled={pending} style={{ margin: 0, padding: 0, border: 0, minWidth: 0 }}>
          <legend style={{ padding: 0, fontWeight: 600 }}>Which tool should check the findings?</legend>
          {rivalChoices(status).map((item) => (
            <label key={item.id} style={{ display: "flex", alignItems: "center", gap: 10, minHeight: 44, cursor: pending ? "default" : "pointer" }}>
              <input type="radio" name="rival" value={item.id} checked={item.id === choice} disabled={pending}
                style={{ accentColor: "var(--action)" }} onChange={() => { if (!pending) onChoose(item.id) }} />
              {item.label}
            </label>
          ))}
        </fieldset>
      )}
      {panel && <p style={notice ? textStyle : { ...textStyle, color: "var(--warn)" }}>
        {notice || "The notice for this choice is missing, so it cannot be turned on."}
      </p>}
      {problem && message("warn", "Unchecked", problem)}
      {error && message("bad", "Error", error)}
      {panel && (
        <div style={row}>
          {notice && actionButton("Agree and turn on", onAgree, pending, true)}
          {actionButton("Cancel", onCancel, pending)}
        </div>
      )}
    </section>
  )
}

/** Loads the rival on mount. Renders nothing while that read is in flight or fails. */
export function RivalSetting({ fetcher }: { fetcher?: RivalFetcher }) {
  const [status, setStatus] = useState<RivalStatus | null>(null)
  const [panel, setPanel] = useState(false)
  const [choice, setChoice] = useState("auto")
  const [error, setError] = useState("")
  const [pending, setPending] = useState(false)
  const sending = useRef(false) // blocks a second POST before the disabled buttons render
  const box = useRef<HTMLDivElement>(null)
  const moveFocus = useRef(false) // the pressed button is about to disappear or be disabled

  useEffect(() => {
    let live = true
    loadRival(fetcher).then((next) => { if (live) setStatus(next) })
    return () => { live = false }
  }, [fetcher])

  useEffect(() => {
    if (pending || !moveFocus.current) return
    moveFocus.current = false
    box.current?.querySelector<HTMLElement>(panel ? "input:checked" : "button:last-of-type")?.focus()
  }, [panel, pending])

  if (!status) return null

  const show = (open: boolean) => {
    if (sending.current) return
    moveFocus.current = true
    if (open) setChoice(rivalNotice(status, status.setting) ? status.setting : "auto")
    setError("")
    setPanel(open)
  }
  const send = (setting: string) => {
    if (sending.current) return
    sending.current = moveFocus.current = true
    setPending(true)
    setError("")
    saveRival(setting, fetcher).then((saved) => {
      setStatus({ ...status, setting: saved.setting })
      setPanel(false)
    }, (err: Error) => setError(err.message)).finally(() => {
      sending.current = false
      setPending(false)
    })
  }

  return (
    <div ref={box}>
      <RivalSettingView
        status={status} panel={panel} choice={choice} error={error} pending={pending}
        onOpen={() => show(true)}
        onCancel={() => show(false)}
        onChoose={(id) => { setChoice(id); setError("") }}
        onAgree={() => { if (rivalNotice(status, choice)) send(choice) }}
        onTurnOff={() => send("off")}
      />
    </div>
  )
}
