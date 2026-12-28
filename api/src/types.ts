export type RoninStatus = 'idle' | 'running' | 'done' | 'error'

export interface VerdictRecord {
  reflex_id: string
  command?: string
  verdict: 'CONFIRMED' | 'REFUTED' | 'SUSPECT'
  reasoning: string
  evidence: string
  cycle_id: string
  ts: string
  // Governance opt-in grant — sensei-cycle may set true on a CONFIRMED verdict
  // for a mechanism-backed metric (Phase 4). Optional: pre-grant callers and
  // legacy verdict posters omit it without changing semantics.
  reflex_ready?: boolean
}

export interface VerdictMapEntry extends VerdictRecord {
  expiresAt: number  // Date.now() + 24 * 60 * 60 * 1000
}

// WebSocket message types — Server → Client
export type ServerMsg =
  | { type: 'exec_status'; status: RoninStatus }
  | { type: 'exec_output'; line: string }
  | { type: 'auto_reflex_start'; metric: string; tier: string; command: string; category?: string; message?: string }
  | { type: 'auto_reflex_output'; metric: string; line: string }
  | { type: 'auto_reflex_done'; metric: string; command: string; status: 'done' | 'error' | 'timeout'; improved: boolean; stuck: boolean }
  | { type: 'auto_reflex_stuck'; metric: string; command: string; consecutiveNoImprovement: number }
  | { type: 'auto_reflex_pending'; metric: string; command: string; tier: string; windowMs: number; cancelKey: string }
  | { type: 'auto_reflex_skipped'; reflex_id: string; reason: string }

// WebSocket message types — Client → Server
export type ClientMsg =
  | { type: 'exec'; command: string; scope?: string }
  | { type: 'ping' }
