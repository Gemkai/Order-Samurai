import { IconTorii, IconShuriken, IconKatana, IconFan, IconArmor, IconYinYang } from "@/components/SamuraiIcons"

export type GlyphKey = "overview" | "bow" | "sword" | "brush" | "arts" | "reports"

export function NavIcon({ k, size, color }: { k: GlyphKey; size: number; color?: string }) {
  const props = { size, style: { flexShrink: 0, color } }
  if (k === "overview") return <IconTorii {...props} />
  if (k === "bow")      return <IconShuriken {...props} />
  if (k === "sword")    return <IconKatana {...props} />
  if (k === "brush")    return <IconFan {...props} />
  if (k === "arts")     return <IconArmor {...props} />
  if (k === "reports")  return <IconYinYang {...props} />
  return null
}
