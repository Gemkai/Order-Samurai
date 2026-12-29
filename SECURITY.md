# Security Policy & Governance Posture

Order Samurai is designed to secure agentic coding workflows. We take the security of our governance layer and the security of your agent fleet seriously.

## Supported Versions

| Version | Supported |
| ------- | --------- |
| 2.6.x   | :white_check_mark: |
| < 2.6   | :x: Upgrade to the current release |

## Reporting a Vulnerability

If you discover a potential security flaw, prompt-injection bypass, missed or logged-in-full credential, or security gate bypass in Order Samurai:

1. **Report privately** through [GitHub private vulnerability reporting](https://github.com/Gemkai/Order-Samurai/security/advisories/new). If you cannot use GitHub, email `support@agentica-llc.biz`. Do not post vulnerability details or secrets in public issues.
2. **Include details**: Steps to reproduce, agent runtime used (Claude Code, etc.), tool inputs/outputs, and sample logs if safe to share.
3. **Response timeline**: We aim to acknowledge within 24–48 business hours. This is a target, not a staffed response guarantee; triage and patch timing depend on severity and investigation.
4. **Public Disclosure**: Please allow us to patch the issue before making public disclosures.

## Security Guarantees & Architecture

- **Data Boundary**: Local by default, with zero product telemetry collected by Order Samurai. All metric aggregation, secret detection, and kill-chain analysis happen on your local filesystem (`~/.samurai/`, `~/.claude/data/` for the secret detection log, and `~/.claude/telemetry/` if you turn on the session recorder).
- **Gate failure behaviour**: The reflex repair gate blocks on failure (`BUSHIDO_FAIL_OPEN=false`). The prompt-injection guard is a separate hook and differs by harness: if the guard itself errors or receives a malformed payload, the call goes through on Claude Code and Codex (fails open) and is blocked on Cursor and Gemini CLI (fails closed).
- **Secret Detection**: On Claude Code, a PostToolUse hook scans Bash and Read output for credentials and logs each detection. It does not redact what the agent receives, and it is not installed for Codex, Cursor or Gemini CLI.
- **Prompt Injection Defense**: A pre-tool hook blocks tool calls whose input matches known prompt-injection patterns (kill-chain 13). Softer matches are logged; an optional local-model second look runs on localhost only and fails open. It does not block destructive shell commands.
