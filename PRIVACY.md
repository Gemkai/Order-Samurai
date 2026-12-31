# Order Samurai — Privacy Policy

*Effective Date: July 20, 2026*

At **Order Samurai**, privacy is not a feature — it is a core architectural invariant. Order Samurai performs governance analysis **locally by default**, with **no telemetry sent to Order Samurai**. Optional third-party AI review only occurs when you explicitly enable a cloud LLM provider with your own credentials — see below.

---

## 1. Local-First Analysis, No Telemetry to Order Samurai

- **100% On-Device Storage**: All telemetry, metric snapshots, agent session logs, secret detection events, and dashboard state files are stored locally in your filesystem (`~/.samurai/`, `~/.claude/data/` or project-relative `.tmp/`).
- **Optional Session Recorder**: Off unless you run `samurai recorder on`. When a Claude Code session ends, it updates the dashboard and adds
  one line to `~/.claude/telemetry/telemetry.jsonl` with the time, the project folder's name, session id, model, token counts, an
  estimated cost, the names of the tools and skills used, counts of calls, errors, prompts, subagents and words, labels worked out from these, and how often certain words (such as "again" or "not working") appeared. It reads the
  session's transcript to count these and stores no prompts, replies or code. `samurai recorder off` stops it and keeps the file.
- **No Remote Event Tracking**: Order Samurai does not ping remote tracking endpoints, Google Analytics, Mixpanel, or custom telemetry servers.
- **No Code or Prompt Harvesting by Order Samurai**: Your source code, subagent prompts, internal documentation, and LLM conversations are never uploaded to any Order Samurai server. If you explicitly configure a third-party cloud LLM provider (e.g. Gemini, Anthropic, OpenRouter) with your own API key for AI-assisted review, prompts are sent directly to that provider under its own privacy terms — Order Samurai does not intermediate, log, or retain that traffic.

---

## 2. Information Handled During Commercial Checkout (Pro Tier)

When purchasing Order Samurai Pro ($199 Lifetime License) via our Merchant of Record:

- **Payment Data**: Payment processing is handled securely by our Merchant of Record. Order Samurai maintainers never store or transmit raw credit card or banking details.
- **Customer Email & License Key**: Our Merchant of Record collects your email address to issue your digital receipt, tax invoice, and Order Samurai Pro license key.
- **The Rival (Pro, off by default)**: if you turn it on with `samurai agents rival`, each dashboard agent's report and the evidence behind it are also sent to the provider of a second coding tool you have installed, under your own account and that provider's terms. It is told to read only this project, but it is able to read other files your user account can read, and it may load your own instruction files for that tool, such as `~/.codex/AGENTS.md`. Grok Build also sends the names, descriptions and file paths of the skills you have installed. The same goes for the agent itself. `samurai agents rival off` stops it. Nothing goes to Order Samurai.
- **The Rival on Your API Key (Pro, off by default)**: `samurai agents rival openai` sends each report and the evidence behind it directly from your machine to OpenAI's API, under your own key and OpenAI's terms, with storage of the response turned off (`store: false`). It can't open files. Order Samurai reads the key from `OPENAI_API_KEY` or your system keychain, sends it only to `api.openai.com`, and never writes it to a file, log or report.
- **License Activation**: `samurai activate` validates current-store keys online with Gumroad and stores the entitlement locally. Existing legacy Lemon Squeezy entitlements are re-checked with Lemon Squeezy; new keys are never sent there. Once the entitlement has settled, normal use reads the record without a heartbeat; it does not verify a cryptographic public-key signature. Refund status is checked at activation and then re-checked with the provider at most once a day, without using an activation, until the first successful check after the 21-day refund window (the 14-day guarantee plus 7 days for processing); a refund, chargeback or disabled key reported by the provider reverts the machine to Free. A network failure never revokes; if no check succeeds after the window, the daily re-checks continue. After that first successful check the entitlement settles and is not checked again unless you run `samurai license --refresh`.

---

## 3. Local Data Rights & Control

Because all data remains on your local filesystem, you have total control over your governance records:
- **Deletion**: run `python3 ~/.samurai/core/bin/samurai uninstall`. It removes the hooks from your coding agents, saves
  a Pro license to `~/order-samurai-license-backup.json`, and then deletes `~/.samurai/` with all local state, logs, and
  metric history. **This is irreversible.** The data is gone only when the command ends with "uninstalled cleanly".
  - If it stops because of a hook in one of your agents' settings, fix that and run it again, or add `--force` to the same command.
  - Some files stay outside `~/.samurai/`. The license backup holds your license key and purchase email in plain text, and
    replaces any earlier backup: to use it again, copy it to `~/.samurai/license.json` after reinstalling, which does not use
    another activation. Otherwise delete it. `secret_scrubber_realtime.jsonl` (labels and counts of detected secrets, not the
    secrets) and `auto_eureka_skills.md` (a dashboard report) may be in `~/.claude/data/`, and the session recorder's
    `telemetry.jsonl` in `~/.claude/telemetry/`; delete them if you do not want them.
    Python packages the installer added for your user account also stay.
  - Do not delete `~/.samurai/` by hand: the hooks would stay registered and point at a missing file, which can block your
    agent's tool calls.
  - If you run Order Samurai from a git clone, use `python3 bin/samurai uninstall` there. State files in the clone stay until
    you delete the clone.
- **Inspection**: All state files (`wid_payload.json`, `autonomic_events.jsonl`, `kill_chain_events.jsonl`) are open, human-readable JSON/JSONL format.

---

## 4. Updates & Security Policy

`samurai doctor` and the dashboard refresh check for a newer release at most once a day, on Free and Pro alike. The check is a plain HTTPS GET of the public `dist/build-record.json` file from the same GitHub address the installer downloads from (`raw.githubusercontent.com`). It sends no license key, email, telemetry or other data about you or your machine; like any web request, GitHub sees your IP address. The result is cached in `~/.samurai/update_check.json`. If you are offline the check is skipped silently. Set `SAMURAI_NO_UPDATE_CHECK=1` to turn it off.

---

## 5. Contact Us

If you have any privacy questions or concerns:
- **Email**: `support@agentica-llc.biz`
- **Security**: [GitHub private vulnerability reporting](https://github.com/Gemkai/Order-Samurai/security/advisories/new), or `support@agentica-llc.biz` if you cannot use GitHub
