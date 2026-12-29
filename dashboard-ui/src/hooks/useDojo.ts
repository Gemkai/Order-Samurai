import { useEffect, useRef, useState } from 'react'

export type RoninStatus = 'idle' | 'running' | 'done' | 'error'

export interface PendingApproval {
  command: string
  tier: string
  windowMs: number
  cancelKey: string
}

export interface DojoProps {
  connected: boolean
  /** The command currently running (or last ran) via exec. */
  execCommand: string | null
  execStatus: RoninStatus
  execOutput: string[]
  /** Reflex IDs the ReflexEngine is currently handling autonomously (auto_reflex_start → done/stuck). */
  activeReflexIds: Set<string>
  /** Reflexes awaiting approval before the ReflexEngine will fire them. Keyed by metric ID. */
  reflexPendingApprovals: Map<string, PendingApproval>
  /** Streaming output lines per metric from auto_reflex skill executions. */
  reflexOutput: Record<string, string[]>
  exec: (command: string, scope?: string) => void
  cancelReflex: (cancelKey: string) => Promise<void>
}

export function useDojo(): DojoProps {
  const [connected, setConnected] = useState(true)
  const [execCommand, setExecCommand] = useState<string | null>(null)
  const [execStatus, setExecStatus] = useState<RoninStatus>('idle')
  const [execOutput, setExecOutput] = useState<string[]>([])
  const [activeReflexIds, setActiveReflexIds] = useState<Set<string>>(new Set())
  const [reflexPendingApprovals, setReflexPendingApprovals] = useState<Map<string, PendingApproval>>(new Map())
  const [reflexOutput, setReflexOutput] = useState<Record<string, string[]>>({})
  const wsRef = useRef<WebSocket | null>(null)
  const retryRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const retryCountRef = useRef(0)

  useEffect(() => {
    let destroyed = false

    const connect = () => {
      if (destroyed) return
      try {
        const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
        const socket = new WebSocket(`${proto}//${window.location.host}/ws`)
        wsRef.current = socket

        socket.onopen = () => { if (!destroyed) { retryCountRef.current = 0; setConnected(true) } }
        socket.onclose = () => {
          if (destroyed) return
          setConnected(false)
          const delay = Math.min(2000 * 2 ** retryCountRef.current, 30000)
          retryCountRef.current += 1
          retryRef.current = setTimeout(connect, delay)
        }
        socket.onerror = () => { socket.close() }
        socket.onmessage = (ev) => {
          if (destroyed) return
          try {
            const msg = JSON.parse(ev.data as string) as { type: string; [k: string]: unknown }
            if (msg.type === 'exec_status') {
              setExecStatus(msg['status'] as RoninStatus)
            } else if (msg.type === 'exec_output') {
              setExecOutput((prev) => [...prev.slice(-499), msg['line'] as string])
            } else if (msg.type === 'auto_reflex_start') {
              const id = msg['metric'] as string
              setActiveReflexIds((prev) => new Set(prev).add(id))
              // Clear any pending approval once the engine actually starts executing
              setReflexPendingApprovals((prev) => { const n = new Map(prev); n.delete(id); return n })
            } else if (msg.type === 'auto_reflex_done' || msg.type === 'auto_reflex_stuck') {
              const id = msg['metric'] as string
              setActiveReflexIds((prev) => { const n = new Set(prev); n.delete(id); return n })
              setReflexPendingApprovals((prev) => { const n = new Map(prev); n.delete(id); return n })
            } else if (msg.type === 'auto_reflex_pending') {
              const id = msg['metric'] as string
              setReflexPendingApprovals((prev) => new Map(prev).set(id, {
                command: msg['command'] as string,
                tier: msg['tier'] as string,
                windowMs: msg['windowMs'] as number,
                cancelKey: msg['cancelKey'] as string,
              }))
            } else if (msg.type === 'auto_reflex_output') {
              const id = msg['metric'] as string
              const line = msg['line'] as string
              setReflexOutput((prev) => ({ ...prev, [id]: [...(prev[id] ?? []).slice(-49), line] }))
            }
          } catch { /* ignore malformed */ }
        }
      } catch {
        const delay = Math.min(2000 * 2 ** retryCountRef.current, 30000)
        retryCountRef.current += 1
        retryRef.current = setTimeout(connect, delay)
      }
    }

    connect()

    return () => {
      destroyed = true
      if (retryRef.current) clearTimeout(retryRef.current)
      wsRef.current?.close()
    }
  }, [])

  const send = (msg: object) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(msg))
    }
  }

  const cancelReflex = async (cancelKey: string) => {
    await fetch(`/api/reflex/cancel/${encodeURIComponent(cancelKey)}`, { method: 'POST' })
  }

  return {
    connected,
    execCommand,
    execStatus,
    execOutput,
    activeReflexIds,
    reflexPendingApprovals,
    reflexOutput,
    exec: (command, scope) => {
      setExecCommand(command)
      setExecOutput([])
      setExecStatus('idle')
      send({ type: 'exec', command, ...(scope ? { scope } : {}) })
    },
    cancelReflex,
  }
}
