import { execFile } from 'child_process'
import path from 'path'
import { resolvePythonBin } from './python-bin.js'
import { ORDER_SAMURAI_ROOT } from './state.js'

/** Arguments that run the agent behind a dashboard command. `--name=value` keeps a value that
 *  starts with a dash from being read as an option. */
export function agentRunArgs(command: string, scope?: string): string[] {
  const args = [path.join(ORDER_SAMURAI_ROOT, 'bin', 'run_agent.py'), `--command=${command}`]
  return scope ? [...args, `--scope=${scope}`] : args
}

const RIVAL_SETTINGS = ['auto', 'claude', 'codex', 'gemini', 'grok', 'openai', 'off']
export const isRivalSetting = (value: unknown): value is string =>
  typeof value === 'string' && RIVAL_SETTINGS.includes(value)

/** Run bin/run_agent.py for the rival's setting. It owns the rules (Pro only, off by default). */
export function runRival(arg: string): Promise<{ code: number; stdout: string; stderr: string }> {
  return new Promise((resolve) => {
    execFile(resolvePythonBin(), [path.join(ORDER_SAMURAI_ROOT, 'bin', 'run_agent.py'), arg],
      { cwd: ORDER_SAMURAI_ROOT, timeout: 20_000, env: { ...process.env, ORDER_SAMURAI_ROOT } },
      (error, stdout, stderr) => {
        const code = error ? (typeof error.code === 'number' ? error.code : 1) : 0
        resolve({ code, stdout: String(stdout), stderr: String(stderr) })
      })
  })
}

/** Turns chunks of output into whole lines, so that a verdict is never cut in two. */
export function lineBuffer(emit: (line: string) => void): { push: (chunk: string) => void; end: () => void } {
  let rest = ''
  const send = (line: string) => { if (line.trim()) emit(line) }
  return {
    push: (chunk) => {
      const lines = (rest + chunk).split('\n')
      rest = lines.pop() ?? ''
      lines.forEach(send)
    },
    end: () => { send(rest); rest = '' },
  }
}
