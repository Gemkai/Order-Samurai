import path from 'path'
import { ORDER_SAMURAI_ROOT } from './state.js'

/** Arguments that run the agent behind a dashboard command. `--name=value` keeps a value that
 *  starts with a dash from being read as an option. */
export function agentRunArgs(command: string, scope?: string): string[] {
  const args = [path.join(ORDER_SAMURAI_ROOT, 'bin', 'run_agent.py'), `--command=${command}`]
  return scope ? [...args, `--scope=${scope}`] : args
}
