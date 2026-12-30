import path from 'path'
import { fileURLToPath } from 'url'

// GOVERNANCE_ROOT and WID_PAYLOAD_PATH - used by ReflexEngine
export const GOVERNANCE_ROOT: string = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)), '..', '..'
)

// Derived from the repo location, NOT a hardcoded machine path: the old
// Windows-era default (a hardcoded C:\Users\...\ path) silently broke every state endpoint
// on this Mac — health reported ONLINE while toggle/auto-remediation failed
// with "state write failed" because DOJO_STATE.json resolved to a dead path.
// This copy's layout is flat (api/, dashboard-ui/, bin/, state/ are siblings
// under GOVERNANCE_ROOT) — do NOT append 'Order Samurai' here, that lands on
// a phantom nested folder instead of the real state/ dir one level up.
export const ORDER_SAMURAI_ROOT: string =
  process.env['ORDER_SAMURAI_ROOT'] ?? GOVERNANCE_ROOT

export const WID_PAYLOAD_PATH: string =
  process.env['WID_PAYLOAD_PATH'] ??
  path.join(GOVERNANCE_ROOT, 'dashboard-ui', 'public', 'wid_payload.json')

// P4: versioned contract for the wid_payload envelope. The Python producer
// (agentica_core.aggregate.write_payload) validates the SAME file on write.
export const WID_PAYLOAD_SCHEMA_PATH: string =
  path.join(GOVERNANCE_ROOT, 'schema', 'wid_payload.schema.json')

// Agent-output contracts (A1). These MUST stay draft-07: reflex-engine validates
// them with ajv's draft-07 build, which rejects a 2020-12 $schema outright, while Python
// jsonschema 4.26 accepts 2020-12 happily. Get the draft wrong and every Python
// test passes while the TS side dies at boot — that asymmetry is why the draft is
// pinned in the schema files' own comments too.
export const SENSEI_LEDGER_ROW_SCHEMA_PATH: string =
  path.join(GOVERNANCE_ROOT, 'schema', 'sensei_ledger_row.schema.json')
export const REMEDIATION_RESULT_SCHEMA_PATH: string =
  path.join(GOVERNANCE_ROOT, 'schema', 'remediation_result.schema.json')
export const SCOUT_FINDING_SCHEMA_PATH: string =
  path.join(GOVERNANCE_ROOT, 'schema', 'scout_finding.schema.json')
// The POST /api/reflex/verdicts wire shape. Named for the VerdictRecord type it
// validates, NOT for the ledger's `rival_verdict` string field — different objects.
export const VERDICT_RECORD_SCHEMA_PATH: string =
  path.join(GOVERNANCE_ROOT, 'schema', 'verdict_record.schema.json')
