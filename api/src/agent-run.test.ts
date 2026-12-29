import { readFileSync } from 'fs'
import { fileURLToPath } from 'url'
import { describe, expect, it } from 'vitest'
import { agentRunArgs } from './agent-run.js'

describe('dashboard agent runs', () => {
  it('runs the shipped agent for the command', () => {
    const [script, ...rest] = agentRunArgs('/security-audit')
    expect(script).toMatch(/bin.run_agent\.py$/)
    expect(rest).toEqual(['--command=/security-audit'])
  })

  it('passes a project name as a value, never as an option', () => {
    expect(agentRunArgs('/insights', '--tool=claude')).toContain('--scope=--tool=claude')
  })

  it('no longer lets a dashboard command edit files', () => {
    const source = readFileSync(fileURLToPath(new URL('./server.ts', import.meta.url)), 'utf8')
    expect(source).not.toContain('acceptEdits\'')
  })
})
