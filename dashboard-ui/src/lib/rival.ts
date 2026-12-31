/** Dashboard client for the rival: a second tool that tries to refute an agent's findings. */

export interface RivalStatus {
  pro: boolean
  setting: string
  installed: string[]
  tools: Record<string, string>
  notices: Record<string, string>
  problems: Record<string, string>
}

export type RivalFetcher = (url: string, init?: RequestInit) => Promise<Pick<Response, "ok" | "json">>

const SAVE_FAILED = "The rival setting could not be saved."

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value)
}

function isStringRecord(value: unknown): value is Record<string, string> {
  return isRecord(value) && Object.values(value).every((item) => typeof item === "string")
}

function isInstalled(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string" && item.length > 0)
}

function normalizeRival(value: unknown): RivalStatus | null {
  if (!isRecord(value)) return null
  const { pro, setting, installed, tools, notices, problems } = value
  if (typeof pro !== "boolean") return null
  if (typeof setting !== "string" || setting.length === 0) return null
  if (!isInstalled(installed)) return null
  if (!isStringRecord(tools) || !isStringRecord(notices) || !isStringRecord(problems)) return null
  if (setting !== "auto" && setting !== "off" && typeof tools[setting] !== "string") return null
  return { pro, setting, installed, tools, notices, problems }
}

/** The rival status. Null when the request fails or the body is not the expected shape. */
export async function loadRival(fetcher: RivalFetcher = fetch): Promise<RivalStatus | null> {
  try {
    const res = await fetcher("/api/agents/rival", { cache: "no-store" })
    if (!res.ok) return null
    return normalizeRival(await res.json())
  } catch {
    return null
  }
}

/** Saves the rival setting. Throws an Error whose message is the server's error text. */
export async function saveRival(setting: string, fetcher: RivalFetcher = fetch): Promise<{ setting: string }> {
  let ok: boolean
  let body: unknown
  try {
    const res = await fetcher("/api/agents/rival", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ setting }),
      cache: "no-store",
    })
    ok = res.ok
    body = await res.json()
  } catch {
    throw new Error(SAVE_FAILED)
  }
  if (ok && isRecord(body) && typeof body.setting === "string" && body.setting) return { setting: body.setting }
  const reason = !ok && isRecord(body) && typeof body.error === "string" ? body.error.trim() : ""
  throw new Error(reason || SAVE_FAILED)
}

/** Automatic, then each installed tool, in the order the status lists them. */
export function rivalChoices(status: RivalStatus): { id: string; label: string }[] {
  const tools = [...new Set(status.installed)].filter((id) => id !== "auto" && id !== "off")
  return [{ id: "auto", label: "Automatic" }, ...tools.map((id) => ({ id, label: status.tools[id] || id }))]
}

/** "Automatic", or the chosen tool's name. */
export function rivalLabel(status: RivalStatus): string {
  return status.setting === "auto" ? "Automatic" : status.tools[status.setting] || status.setting
}

/** What turning this choice on means. Empty for a choice that is not on offer. */
export function rivalNotice(status: RivalStatus, choice: string): string {
  return rivalChoices(status).some((item) => item.id === choice) ? (status.notices[choice] ?? "").trim() : ""
}

export function rivalProblem(status: RivalStatus, setting: string): string {
  return (status.problems[setting] ?? "").trim()
}
