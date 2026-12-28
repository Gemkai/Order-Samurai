import type { ReactNode } from "react"

/** Hosted demo only: names what is in the paid version, above content the demo shows in full. */
export function ProBanner({ children }: { children: ReactNode }) {
  return (
    <aside className="pro-banner" aria-label="Paid version">
      <span className="pro-tag">Pro</span>
      <p>{children}</p>
      <a href="https://jemakaib1.gumroad.com/l/sqwomh" target="_blank" rel="noopener noreferrer">Get Pro for $199, one time</a>
    </aside>
  )
}
