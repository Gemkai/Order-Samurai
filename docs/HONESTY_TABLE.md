# Where the headline numbers come from

Applies to version 2.8 and later. Each dashboard number carries one of these states:

- **Measured**: counted from logs or files on your machine.
- **Estimate**: real counts multiplied by an assumed value per item. The dashboard marks it as an estimate.
- **No data**: the source file is missing or unreadable. The dashboard says so instead of showing a healthy zero.

## Headline metrics

| Pillar | Metric | State | Source | What to know |
|---|---|---|---|---|
| Sword | Attack Chains Disrupted | Measured | `state/kill_chain_events.jsonl` | Counts chains with at least one block this week. Only chain 13 (prompt injection) is blocked today; chain 14 (output exfiltration) is logged, which doesn't count. So it can't go above 1. |
| Bow | Est. Agent Time Saved | Estimate until calibrated | `state/MEDITATION_STATE.json` | Finished backlog items multiplied by minutes per kind of task. A kind counts as calibrated after 5 timed items, or once timing has run for 4 weeks ([policy](../config/calibration_policy.json)). |
| Brush | Cost Savings | Always an estimate | Usage logs, priced at list prices | Change in cost per task against last week, times this week's tasks. A negative number means tasks got dearer. It is not your bill. |
| Arts | Craft Improvements | Measured | `state/MEDITATION_STATE.json` | Count of skill promotions and finished quality items this week. |
| Arts | Est. Human Time Saved | Always an estimate | `state/calibration_coefficients.json` | Uses assumed hours per item that nothing can check. |

Bow, Brush and Arts need Pro. The website demo runs on made-up data.

## Where the security data comes from

| Tool | Injection guard | Secret detector |
|---|---|---|
| Claude Code | Yes | Yes, Bash and Read output only |
| Codex, Gemini CLI, Grok Build, Cursor desktop app | Yes | No |

If the guard itself errors, crashes, runs past 8 seconds or gets input it can't read, the call is blocked
(on Cursor, the 8-second stop relies on Cursor's `failClosed` setting and is untested).
If Codex, Gemini CLI or Grok Build gives up on the hook first (their own hook timeout), the call goes through.
[THREAT_MODEL.md](THREAT_MODEL.md) lists what each guard misses.
