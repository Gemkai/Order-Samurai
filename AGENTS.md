---
name: agents
description: Canonical always-loaded operating manual for any AI agent working in this repo. Read this first. Project identity, non-negotiables, commands, and layout. CLAUDE.md points here.
last_updated: 2026-07-21
---

# Order Samurai

## What This Is

A local-first governance and security layer for autonomous coding-agent fleets. It wraps
agent runtimes (such as Claude Code) with security hooks (a guard that blocks known
prompt-injection phrases, and a Claude Code secret detector that logs secrets and hides them from the model) and aggregates local telemetry into four
business-pillar metrics (SWORD / BOW / BRUSH / ARTS) served by a React dashboard. All
state lives on this machine under `~/.samurai/`; analysis is local by default, with no product telemetry collected by Order Samurai.

## Tier state (Free vs Pro)

The install's tier is a runtime fact of this machine, not a build variant:

- Entitlement source of truth: `~/.samurai/license.json`, read by
  `agentica_core/licensing.py` (Python) and `api/src/licensing.ts` (dashboard API). Both
  fail closed — a missing, malformed, inactive, or refunded entitlement means Free.
- `samurai license` reports the current tier (key and buyer email masked). `samurai activate <key>`
  validates a key online (Gumroad), re-checks it at most daily until the first successful
  check after the 21-day refund window, then the entitlement settles and works offline
  perpetually; `samurai deactivate` reverts to Free.
- On Free, reflex remediation always stages patches for human review in `state/pending_remediation_*.patch`, regardless of
  env vars.
- The dashboard's `/command` buttons run `bin/run_agent.py`, which starts one of the agents in `agents/`
  read-only with the user's own coding tool. Free runs the Security pillar's commands, Pro all of them.
- On both tiers: patches require explicit human review and approval before application.
  Broad autonomous repair and `REFLEX_AUTO_APPLY` are retired; a Pro license does not
  authorize unattended patch application.
- Maintainer/CI Pro testing: `bin/make_dev_license.sh` writes a simulated
  `license.json` accepted by the same fail-closed reader — no gate bypass exists.

## Non-Negotiables

- Security gates fail closed. Never flip a gate to fail-open (`BUSHIDO_FAIL_OPEN` stays
  false) and never soften a block into a warning.
- Licensing fails closed to Free. Never bypass the license readers or persist entitlement
  anywhere other than `~/.samurai/license.json`.
- Local-first: no product telemetry is collected by Order Samurai. License activation
  contacts Gumroad; dependency installation and explicit update checks contact their
  registries. The daily update check (`agentica_core/update_check.py`, opt out with
  `SAMURAI_NO_UPDATE_CHECK=1`) fetches only the public build-record.json. Third-party AI review requires explicit opt-in and redaction. Do not
  enable transmission merely because credentials or a provider CLI are available.
- Honesty invariant: estimates and missing data are marked as such in the dashboard. Never
  present simulated or estimated data as measured.
- No blended pillar scores: pillar status is a worst-tier rollup — a hard FAIL is never
  averaged away.
- Never commit secrets, license keys, or anything from `~/.samurai/`.

## Commands

- Python engine tests: `python3 -m pytest` (from repo root)
- API server: `cd api && npm run dev` · tests: `npm run test:run` · typecheck: `npx tsc --noEmit`
- Dashboard UI: `cd dashboard-ui && npm run dev` (http://localhost:5173) · build:
  `npm run build` · tests: `npm run test:run` · lint: `npm run lint`
- CLI: `./bin/samurai {install,doctor,uninstall,activate,license,deactivate}`
- Shell script syntax check: `for f in bin/*.sh; do bash -n "$f" || exit 1; done` (`bash -n
  bin/*.sh` only checks the first glob match -- every other filename becomes a positional
  arg, not a script to parse -- so it silently skips the rest)

## Layout

- `agentica_core/` — Python governance engine (metric aggregation, licensing, providers)
- `api/` — TypeScript dashboard API server (loopback-bound by default)
- `dashboard-ui/` — React + Vite dashboard and landing page
- `bin/` — CLI, security hooks, and daemons · `config/` — policy files ·
  `schema/` — payload schema · `tests/` — Python test suite
- `docs/solutions/` — documented solutions to past problems (bugs, best practices,
  workflow patterns), organized by category with YAML frontmatter (`module`, `tags`,
  `problem_type`). Relevant when implementing or debugging in documented areas.
- User-facing docs: `README.md`, `docs/ONBOARDING.md` (Free + Pro walkthrough),
  `docs/THREAT_MODEL.md`, `docs/HONESTY_TABLE.md`, `SECURITY.md`, `TERMS.md` / `PRIVACY.md` / `EULA.md`.
