# Security Policy & Governance Posture

Order Samurai is designed to secure agentic coding workflows. We take the security of our governance layer and the security of your agent fleet seriously.

## Supported Versions

| Version | Supported |
| ------- | --------- |
| 2.8.x   | :white_check_mark: |
| < 2.8   | :x: Upgrade to the current release |

## Reporting a Vulnerability

If you discover a potential security flaw, prompt-injection bypass, missed or logged-in-full credential, or security gate bypass in Order Samurai:

1. **Report privately** through [GitHub private vulnerability reporting](https://github.com/Gemkai/Order-Samurai/security/advisories/new). If you cannot use GitHub, email `support@agentica-llc.biz`. Do not post vulnerability details or secrets in public issues.
2. **Include details**: Steps to reproduce, agent runtime used (Claude Code, etc.), tool inputs/outputs, and sample logs if safe to share.
3. **Response timeline**: We aim to acknowledge within 24–48 business hours. This is a target, not a staffed response guarantee; triage and patch timing depend on severity and investigation.
4. **Public Disclosure**: Please allow us to patch the issue before making public disclosures.

## Security Guarantees & Architecture

What is and isn't protected, risk by risk: [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

- **Data Boundary**: Local by default, with zero product telemetry collected by Order Samurai. All metric aggregation, secret detection, and kill-chain analysis happen on your local filesystem (`~/.samurai/`, `~/.claude/data/` for the secret detection log, and `~/.claude/telemetry/` if you turn on the session recorder).
- **Gate failure behaviour**: The reflex repair gate blocks on failure: if its approval check errors, a skill that can change something does not run, unless you set `BUSHIDO_FAIL_OPEN=true` yourself. The prompt-injection guard is a separate hook: if it errors, crashes, runs past its own 8-second limit or receives input it can't read, the call is blocked (fails closed) on Claude Code, Codex, Gemini CLI, Grok Build and the Cursor desktop app. If Codex, Gemini CLI or Grok Build gives up on the hook itself (their own hook timeout), the call goes through.
- **Secret Detection**: On Claude Code, a PostToolUse hook scans Bash and Read output for credentials, logs each detection and replaces the credential with a placeholder before the model sees it. Not covered: Grep results, files mentioned with `@`, and the output of a command that failed (Claude Code lets no hook change it). A credential there reaches the model and is not logged. Known patterns only. `SAMURAI_HIDE_SECRETS=0` logs without hiding. It is not installed for Codex, Cursor, Grok Build or Gemini CLI.
- **Prompt Injection Defense**: A pre-tool hook blocks tool calls whose input matches known prompt-injection patterns (kill-chain 13). Softer matches are logged; an optional local-model second look runs on localhost only and fails open. It does not block destructive shell commands.
- **Dashboard agents**: The agents behind the dashboard's buttons run in your own Claude Code, Codex, Gemini CLI or Grok Build, under your account with that provider, with only file-reading tools (Codex: its read-only sandbox) and no web search or MCP server. They are told to stay in the project, but they are able to read other files your user account can read. What they read goes to that provider's model. A fix is saved as a patch for your review; nothing is applied. They only start when you press a button or run `samurai agents run`. If you turn on the rival (Pro, off by default), a second tool then gets the report, the evidence and the same read-only access, so that goes to a second provider too. With `samurai agents rival openai` it is instead one call to OpenAI's API on your key: that model gets the report and the evidence, and no access to files. The key is read from the environment or the system keychain, follows no redirect, and is kept out of output and error messages.
