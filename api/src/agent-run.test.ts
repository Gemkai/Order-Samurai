import { readFileSync } from 'fs'
import { fileURLToPath } from 'url'
import { describe, expect, it } from 'vitest'
import { agentRunArgs, isRivalSetting, lineBuffer } from './agent-run.js'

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

describe('the rival', () => {
  it('accepts only the known settings', () => {
    expect(['auto', 'grok', 'openai', 'off'].every(isRivalSetting)).toBe(true)
    expect([undefined, '', 'gpt', 'auto --rival=off', ['auto']].some(isRivalSetting)).toBe(false)
  })

  it('never cuts a verdict line in two', () => {
    const lines: string[] = []
    const buffer = lineBuffer((line) => lines.push(line))
    buffer.push('one\n- Finding 1: **conf')
    buffer.push('irmed**. ok\n\nlast')
    buffer.end()
    expect(lines).toEqual(['one', '- Finding 1: **confirmed**. ok', 'last'])
  })

  it('can only be read and changed from this machine', () => {
    const source = readFileSync(fileURLToPath(new URL('./server.ts', import.meta.url)), 'utf8')
    for (const method of ['get', 'post']) expect(source).toContain(`app.${method}('/api/agents/rival', requireLocalTrusted`)
  })
})
