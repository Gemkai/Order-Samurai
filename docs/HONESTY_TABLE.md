# Where the headline numbers come from

Applies to version 2.9 and later. Each dashboard number carries one of these states:

- **Measured**: counted from logs or files on your machine.
- **Estimate**: real counts multiplied by an assumed value per item. The dashboard marks it as an estimate.
- **No data**: the source file is missing or unreadable. The dashboard says so instead of showing a healthy zero.

## Headline metrics

| Pillar | Metric | State | Source | What to know |
|---|---|---|---|---|
| Sword | Hardcoded Secrets Found | Measured | The secret scan of the files Order Samurai watches | Counts credentials in a known format. A match is a candidate, not a confirmed leak. |
| Bow | Scheduled job failures | Measured | The latest mechanism audit | A snapshot of jobs whose last recorded run failed. With no scheduled job on record, Verifier Pass Rate takes its place. |
| Brush | Estimated cost (partial coverage) | Always an estimate | Usage logs, priced at list prices | Usage without a known price is left out. It is not your bill. |
| Arts | Documentation gaps | Measured | Code changes and their documents | Counts changes without a matching document. It doesn't judge whether a document is right. |

Metrics that didn't help anyone decide what to do are retired. They sit under Historical metrics at the
bottom of each pillar page and never count toward a pillar's status. Attack Chains Disrupted is one of them:
only chain 13 (prompt injection) is blocked today, so it can't go above 1. Est. Agent Time Saved, Cost Savings,
Craft Improvements and Est. Human Time Saved are retired too.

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
