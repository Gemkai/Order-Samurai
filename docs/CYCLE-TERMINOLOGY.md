# Cycle Terminology (canon)

The loops in the code, what each name means, and what is gone.

## In use

- **Reflex engine** (`api/src/reflex-engine.ts`): watches the metrics and matches a breach to a
  repair skill. Every run is subject to the approval policy.
- **Approval policy** (Bushido, `agentica_core/bushido_engine.py`): decides whether a skill runs,
  waits in a queue, or needs you. `bash bin/ronin approve-hitl` lists and approves what waits.
- **Ronin mode** is a setting of that policy, not a program. When on, it runs queued items without
  asking; items that need you, and hard stops, still wait. It is off unless `BUSHIDO_RONIN_GLOBAL`
  or `state/MEDITATION_STATE.json` turns it on.
- **Budget check:** autonomous work needs a current UTC-day `state/budget_ledger.json` with valid
  `spent_usd` and `daily_limit_usd`. A missing, stale or exhausted ledger blocks it. This is not a
  spend cap on your agents.
- **Sensei verdicts:** the API accepts verdicts at `/api/reflex/verdicts`. A REFUTED verdict
  silences a reflex for 24 hours. The cycle that produces them does not ship here.

## Removed

- **Meditation cycle** (the per-pillar AI repair run: `bin/ronin-pillar`, `prompts/`, and the
  dashboard's run button): removed after v2.6.0. `MEDITATION_STATE.json` keeps its name because the
  approval policy still reads it.
- **Keiko** (the overnight batch of those runs, also called the Nightly Dojo) and the **Ronin
  background daemon**: removed after v2.5.2.
