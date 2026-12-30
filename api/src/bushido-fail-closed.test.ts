import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ReflexEntry } from './reflex-engine.js'

// The approval check runs in Python. If it can't run at all, a skill that can change
// something must not start, unless the operator explicitly chose fail-open.

const spawnSync = vi.hoisted(() => vi.fn(() => ({ error: new Error('no python'), status: null, stdout: '', stderr: '' })))
vi.mock('child_process', async (original) => ({ ...(await original<object>()), spawnSync }))

async function blocked(failOpen?: string): Promise<boolean> {
  vi.resetModules()
  vi.stubEnv('BUSHIDO_FAIL_OPEN', failOpen)
  const { ReflexEngine } = await import('./reflex-engine.js')
  const engine = new ReflexEngine('claude') as unknown as {
    _isBushidoBlocked: (e: ReflexEntry) => boolean
    _isSkillReadonly: (c: string) => boolean
  }
  engine._isSkillReadonly = () => false
  return engine._isBushidoBlocked({
    id: 'metric:arts:Doc_Parity_Issues', tier: 'CRITICAL', command: '/wiki', status: 'active', source: 'metric',
  })
}

describe('approval check failure', () => {
  afterEach(() => vi.unstubAllEnvs())

  it('blocks by default', async () => expect(await blocked()).toBe(true))
  it('blocks on any value other than true', async () => expect(await blocked('yes')).toBe(true))
  it('allows only when BUSHIDO_FAIL_OPEN=true', async () => expect(await blocked('true')).toBe(false))
})
