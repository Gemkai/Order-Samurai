# Order Samurai

Local guardrails for AI coding agents. Order Samurai checks the tool calls your agent makes, blocks
known prompt-injection phrases, logs leaked credentials on Claude Code, and estimates what your
agents cost. It runs on your machine and sends no telemetry.

## Install

```bash
curl -fsSL https://www.ordersamurai.ai/install.sh | bash
```

Needs macOS or Linux and Python 3.11+. It works with Claude Code, Codex, Cursor, Grok Build and
Gemini CLI; coverage differs by tool. Restart your agent afterwards, and in Codex run `/hooks` to approve the
hook. Then:

```bash
python3 ~/.samurai/core/bin/samurai doctor      # check that the guards work (--live tests each tool)
python3 ~/.samurai/core/bin/samurai audit       # spend estimate and health report
python3 ~/.samurai/core/bin/samurai uninstall   # remove it
```

**What it does not do.** It is not a sandbox: it does not block destructive commands or cap
spending. It hides known secrets from the agent only on Claude Code, in Bash and Read output. It
matches known injection phrases, so new wording can get through, and text that quotes those phrases
can be blocked. See the [threat model](docs/THREAT_MODEL.md) for each risk and what
covers it, and the [onboarding guide](docs/ONBOARDING.md) for what each tool gets.

The rest of this file is for contributors working from a checkout.

## How the repository works

Policy lives in `config/` as executable JSON contracts; one verifier in `execution/`
enforces each contract; `order-samurai audit` runs the repository-policy set as a CI gate and
`execution/doctor.py` runs the workstation-health set.

## Requires a checkout

**`audit` needs the `config/` contracts, and `pip install` does not ship them.** Installing the
package gives you the verifiers but not the policy they enforce, so run the audit from a checkout:

```bash
cd <order-samurai-checkout>
python3 -m execution.cli audit
```

Run from an install instead and the command exits 2 and tells you this, rather than reporting a
verdict on its own site-packages directory. That refusal is deliberate. Shipping `config/` as
package data would clear the error and make the path-authority check report a clean bill of health
across "the Governance code surface" while actually scanning site-packages — a false pass from a
security tool, which is worse than no answer. Packaging the contracts is only safe together with
target resolution (auditing the repository the operator means), never before it.

`order-samurai --help` and `order-samurai version` work from an install.

## Commands

| Command | What it does |
|---|---|
| `python3 -m execution.cli audit` | Repository-policy verifiers. Exit 1 on any FAIL, 2 if it cannot run |
| `python3 -m execution.cli audit --format json` | Same, machine-readable |
| `python3 -m execution.cli audit --warn-as-error` | Stricter gate: WARN also exits non-zero |
| `python3 execution/doctor.py` | Workstation health — daemons, telemetry, local LLM, exec-chain |
| `python3 execution/score_architecture.py` | Architecture score |
| `python3 -m pytest tests/ -q -m "not live_machine"` | The portable test suite |

`audit` deliberately excludes runtime-health checks (telemetry freshness, local-LLM liveness, daemon
state, live-source payloads). Those describe a live workstation and would fail in a clean CI
checkout for reasons that say nothing about the code under review. They are `doctor`'s job.

Tests marked `live_machine` assert against local services and real launchd state; the profile above
excludes them. Run them only on a host that has those services.

## Audit profiles

Root hygiene asserts a different tier depending on which tree it is looking at, because some
requirements are universal and others are this project's own conventions:

| Tier | Applies to | Requires |
|---|---|---|
| `full` | A nested Agentica checkout — the development repo | `backlog/`, `config/`, `execution/`, `reports/`, `tests/`, `PROJECT.md`, `RONIN_SPEC.md` |
| `baseline` | A standalone distribution | `config/`, `execution/` — without these there is no policy to enforce and nothing to enforce it |

The tier is **derived from the layout**, so the development repo gets the strict tier without anyone
setting anything. Override with `ORDER_SAMURAI_AUDIT_PROFILE=full|baseline`. Every verifier prints
its active profile, so a run at the lenient tier is never mistaken for a strict one.

## Layout

| Path | Contents |
|---|---|
| `config/` | Executable policy contracts. `X.json` governs the repository; `claude_X.json` governs a `~/.claude` runtime — separate surfaces, not duplicates |
| `execution/` | One `verify_*.py` per contract; `doctor.py` aggregates them |
| `bin/` | Operational scripts (triage, audits, scrubbing, installer) |
| `schema/` | JSON Schemas for the agent-output contracts |
| `state/` | Machine-written runtime truth. Read freely; never hand-edit an event log |
| `tests/` | The suite |

## Exit codes

`0` clean · `1` findings · `2` the command could not run (usage error, or policy contracts absent).
A gate that cannot distinguish "clean" from "could not check" is not a gate, so these never collapse.

## Feedback & support

One address for support, bug reports and feedback: **support@agentica-llc.biz**. `samurai doctor` and the installer print it at the end of their output.

## Recent Major Advancements

- **Repair scope (September 23, 2026)**: Broad autonomous LLM repair and auto-apply are retired. Order Samurai supports diagnosis, staged patches for explicit human review and approval, and existing bounded deterministic maintenance. A passing check alone does not authorize applying a repair.
- **Fail-closed reflex gate**: if the approval check behind the reflex repair gate errors, a skill that can change something does not run. Only setting `BUSHIDO_FAIL_OPEN=true` yourself changes that, and `samurai doctor` then fails. The prompt-injection guard is a separate hook: if it errors, crashes, runs past its own 8-second limit or receives input it can't read, the call is blocked (fails closed) on Claude Code, Codex, Gemini CLI, Grok Build and the Cursor desktop app. If Codex, Gemini CLI or Grok Build gives up on the hook itself (their own hook timeout), the call goes through.
- **9 Live Knowledge Retrieval Measurements**: Real-time tracking of embedding cache hit rates, p50/p95 latency, collection search failures, and prompt cache reuse across Claude and Codex.

## Commercial Tiering (Strictly 2 Tiers — Zero Subscriptions)

1. **Free Core ($0 Forever)**: Prompt-injection guard in supported hooks (blocks the call if the guard itself errors), a secret detector on Claude Code that logs secrets and hides them from the model, the full Security pillar with its agents, `samurai audit` with a spend estimate and your newest report, and patch review before anything is applied. No tool guarantees interception of every attack or protection outside registered hooks.
2. **Pro Lifetime ($199 One-Time / Perpetual)**: everything in Free, plus the Bow (operations), Brush (architecture) and Arts (quality) pillars with their agents, and full report and repair history.
