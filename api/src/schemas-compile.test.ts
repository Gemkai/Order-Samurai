import fs from 'fs'
import path from 'path'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Ajv } from 'ajv'
import { AJV_OPTIONS } from './reflex-engine.js'
import { GOVERNANCE_ROOT } from './state.js'

// checkWarnOnly swallows a schema that fails to compile, so an ajv upgrade could switch
// validation off without failing anything else.
const dir = path.join(GOVERNANCE_ROOT, 'schema')

describe('shipped JSON schemas', () => {
  afterEach(() => vi.restoreAllMocks())

  it.each(fs.readdirSync(dir).filter((f) => f.endsWith('.schema.json')))(
    '%s compiles without strict-mode warnings',
    (file) => {
      const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
      const schema = JSON.parse(fs.readFileSync(path.join(dir, file), 'utf8')) as object
      expect(() => new Ajv(AJV_OPTIONS).compile(schema)).not.toThrow()
      expect(warn).not.toHaveBeenCalled()
    },
  )
})
