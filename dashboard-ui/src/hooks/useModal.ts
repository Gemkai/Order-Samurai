import { useLayoutEffect, useRef } from "react"

/** Props for a native modal <dialog className="modal">, open for as long as it is mounted. The browser supplies the
 *  focus trap, Escape, the inert page behind and focus return. Put the padding on an inner box: a click on the dialog
 *  element itself is then a click on the backdrop. */
export function useModal(onClose: () => void) {
  const ref = useRef<HTMLDialogElement>(null)
  // Layout effect: its cleanup runs while the dialog is still in the page, which close() needs to return focus.
  useLayoutEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    return () => dialog?.close()
  }, [])
  return {
    ref,
    className: "modal",
    onCancel: (e: React.SyntheticEvent) => { e.preventDefault(); onClose() },
    onClick: (e: React.MouseEvent) => { if (e.target === e.currentTarget) onClose() },
  }
}
