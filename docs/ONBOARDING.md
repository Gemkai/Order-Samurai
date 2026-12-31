# Onboarding — Order Samurai

Order Samurai has two tiers. **Free** includes the core local checks and dashboard.
**Pro** ($199 lifetime) adds the other three dashboard pillars and full history. This guide covers onboarding for
both, plus verification and troubleshooting.

> Analysis runs locally by default, with no product telemetry collected by Order
> Samurai. Dependency installation and Pro activation need network access. Optional
> third-party AI review transmits review content only after explicit opt-in.
> State lives in `~/.samurai/`.

---

## Tier comparison

| Capability | Free (Apache-2.0) | Pro ($199 lifetime) |
|---|---|---|
| Prompt-injection guard: blocks tool calls that contain known injection phrases | ✅ | ✅ |
| Secret detector on Claude Code: logs credentials seen in Bash and Read output and hides them from the model (not Grep results, `@` mentions or the output of a command that failed) | ✅ | ✅ |
| Fail-closed reflex repair gate (the prompt-injection guard also blocks if it errors) | ✅ | ✅ |
| Security pillar (Sword) in the web dashboard, with its agents | ✅ | ✅ |
| `samurai audit` with spend estimate, newest report | ✅ | ✅ |
| Patch review before anything is applied | ✅ | ✅ |
| **Bow, Brush and Arts pillars, with their agents** | — | ✅ |
| **Full report and repair history** | — | ✅ |
| Estimates and missing data are marked as such | ✅ | ✅ |
| 14-day money-back guarantee | — | ✅ |

Free is not a trial — it is a complete, supported product. Pro adds the other three pillars and full history.

---

## Part 1 — Free onboarding (everyone starts here)

### 1. Install

One-command install (macOS / Linux):

```bash
curl -fsSL https://raw.githubusercontent.com/Gemkai/order-samurai/main/install.sh | bash
```

The installer downloads the archive, verifies its SHA-256, extracts it to
`~/.samurai/core`, registers the security hooks (`samurai install`) and runs
`samurai doctor`. When doctor passes in a terminal, it asks
`Run a full audit now? Results appear in the Reports tab. [Y/n]`; the audit report then
appears in the dashboard's Reports tab (see step 3). Without a terminal, or with
`SAMURAI_NO_PROMPT=1`, it skips the question; run `samurai audit` any time. This
installer does not install the optional report dependencies (the www.ordersamurai.ai
installer does); `bash ~/.samurai/core/bin/install.sh` adds them. Alternatively, clone
the public source:

```bash
git clone https://github.com/Gemkai/order-samurai.git
cd order-samurai
python3 -m venv .venv
source .venv/bin/activate
PYTHON="$PWD/.venv/bin/python" bash bin/install.sh
python bin/samurai install
python bin/samurai doctor
```

Python **3.11+** is required. `bin/install.sh` installs dependencies and generates the
first report; `samurai install` separately registers hooks. Stop if either command
fails. Keep the virtual environment activated in future sessions, and add this
checkout's `bin/` to your PATH for the `samurai` shorthand. Launch the dashboard and
Pro scripts from that activated shell: they run `python3` and need those dependencies
on its interpreter path. The hooks do not: they use only the Python standard library.
The current hook command requires a permanent checkout path without spaces.

Homebrew and Linux distribution Pythons refuse `pip install` (PEP 668). Run on one of
them without a virtual environment, `bin/install.sh` puts the dependencies in a private
environment at `~/.samurai/venv` instead.

`samurai install` registers the security hooks for every agent harness it finds and prints
one result line per harness:

- **Claude Code** (found when `~/.claude` exists or `claude` is on your PATH): the
  prompt-injection guard and the secret detector go into `~/.claude/settings.json`.
- **Codex** (found when `codex` is on your PATH or the ChatGPT app's bundled Codex is
  installed): the prompt-injection guard is appended to `$CODEX_HOME/hooks.json`
  (default `~/.codex/hooks.json`). Codex skips a new hook until you approve it: open
  Codex, run `/hooks` and approve the Order Samurai hook. An update that changes the hook
  needs one new approval. Your existing Codex hooks keep
  their content, order and approvals.

- **Cursor** (found when `cursor` or `cursor-agent` is on your PATH or `Cursor.app` is in
  `/Applications`): the prompt-injection guard is added to `~/.cursor/hooks.json` for
  `beforeShellExecution`, `beforeMCPExecution` and `preToolUse` (file writes), marked
  `failClosed` so a crashed or timed-out guard blocks instead of letting the action through.
  A `~/.cursor` folder alone does not count as an install and is skipped. Restart Cursor
  (or reload the window) so it re-reads the file. Your other Cursor hooks keep their
  content and order.
- **Grok Build** (found when `grok` is on your PATH): the prompt-injection guard is added as
  its own file, `$GROK_HOME/hooks/order-samurai.json` (default `~/.grok/hooks/`). Grok
  Build's terminal app does not run the hooks in `~/.cursor/hooks.json` by default (tested
  with version 1.0.121), so the Cursor entry above does not protect it.
- **Gemini CLI** (found when `gemini` is on your PATH): the prompt-injection guard is added
  to the `hooks` section of `~/.gemini/settings.json` as a `BeforeTool` hook. That file
  also holds your auth, theme, MCP servers and every other Gemini setting; Order Samurai
  changes only its own hook entry, keeps the file's permissions and backs it up first. A
  `~/.gemini` folder alone does not count as an install and is skipped (other Google tools
  such as Antigravity also write there). Restart Gemini CLI so it re-reads the file. Your
  other Gemini hooks keep their content and order.

To choose harnesses yourself, run `samurai install --harness claude`, `--harness codex`,
`--harness cursor`, `--harness grok`, `--harness gemini` or a comma list such as `--harness claude,gemini` (or set `SAMURAI_HARNESS`). The choice is remembered on later
installs. Existing configs are backed up to `~/.samurai/backups/` before any change, and
`~/.samurai/install.json` records exactly what was written so uninstall removes only that.

**If the guard itself fails.** An error, a crash, input it can't read or a missing Python all
block the call, and the guard stops itself after 8 seconds and blocks. Codex, Gemini CLI and
Grok Build let a call through if their own hook timeout runs out first; no setting changes
that today.

**What the Codex guard covers.** It scans the `Bash`, `apply_patch` and MCP tool calls Codex
sends to `PreToolUse` hooks (for `apply_patch`, only the lines a patch adds and its file
names). It does **not** cover input written with `write_stdin` to an already-running shell,
other tool routes, or anything at all while hooks are disabled in Codex
(`[features] hooks = false` or a managed policy). The secret detector is not mirrored to
Codex.

**What the Cursor guard covers.** It scans shell commands (`beforeShellExecution`), MCP tool
calls (`beforeMCPExecution`) and `Write` tool calls (`preToolUse`) that the Cursor desktop app
sends to hooks. It does **not** cover file reads, other tools, Tab completions, or any hook
level above or beside the user file (enterprise, team and project `hooks.json` are never
touched). It covers the desktop app only: the terminal app is now Grok Build, which has its
own hook (below), and nobody has tested older `cursor-agent` versions. Order Samurai writes no
secret-detector hook for Cursor.

**Cursor also runs your Claude Code hooks.** Cursor's third-party-hooks import
(Cursor Settings, Agents, Third-Party Imports, "Include Third-Party Plugins, Skills, and Other
Configs", on by default) loads `~/.claude/settings.json`, mapping `PreToolUse` and
`PostToolUse` to `preToolUse` and `postToolUse`. With Claude Code installed, Cursor therefore
also runs the Claude guard (without `failClosed`) and the
Claude secret detector, so a write can be scanned twice. That is harmless, but it means the
`failClosed` entries above are the ones Cursor enforces strictly. Switching that setting off
leaves only the entries in `~/.cursor/hooks.json`.

**Before relying on Cursor protection.** The registered command is `python3 '<path>'`, resolved
from the environment Cursor itself was launched with: on macOS a GUI app often has a shorter
`PATH` than your shell, and `/usr/bin/python3` is a stub that does nothing without the Command
Line Tools. Because the entries are `failClosed`, a `python3` Cursor cannot find blocks every
shell, MCP and `Write` call. Run a harmless command in Cursor after installing and confirm it
still works, then confirm a command containing a known injection phrase is refused.

**What the Grok Build guard covers.** It scans shell commands, file writes and edits, and MCP
tool calls, and web fetches. It does **not** cover file reads or web search. Grok shows hooks only the first
131,000 characters or so of a call, so the guard blocks larger ones. Order Samurai writes no
secret-detector hook for Grok Build.

**What the Gemini CLI guard covers.** It scans the arguments of the shell tool
(`run_shell_command`), the file-writing tools (`write_file`, `replace`), every MCP tool
(`mcp_<server>_<tool>`) and every user-configured discovered tool (`discovered_tool_<name>`)
that Gemini sends to `BeforeTool` hooks, including JSON carried inside an argument string.

**Gemini CLI skips all hooks in folders it does not trust.** Folder trust
(`security.folderTrust.enabled`) is on by default in Gemini CLI 0.46.0, and in a folder it has
not marked trusted Gemini loads no hooks at all, user-level ones included, so Order Samurai's
guard does not run there (very likely including headless `gemini -p` runs). Trust each folder
you work in, or run the manual check below inside the folders you actually use. Doctor prints a
note about this on its Gemini line unless your own settings turn folder trust off.

It does **not** cover `read_file` (reading Order Samurai's own pattern files must keep
working), `web_fetch`, web search, other built-in tools, or anything while hooks are switched
off. Doctor reads only your user `~/.gemini/settings.json`: it reports `hooksConfig.enabled:
false` and the hook listed in `hooksConfig.disabled` there, but a trusted project's
`.gemini/settings.json` can also set `hooksConfig.enabled: false` (that overrides the user
file) or add to `hooksConfig.disabled`, and system settings can do the same. Doctor does not
look at those layers, and Order Samurai never writes hooks into them.

The registered command is `python3 '<path>' --gemini`. The flag makes the guard fail closed:
a block exits 2 with a `{"decision": "deny", ...}` document, and so do input it cannot parse
(for example absurdly deep nesting) and any error of its own, because Gemini proceeds when a
hook prints nothing. In Gemini CLI 0.46.0 a JSON verdict on stdout wins whatever the exit
code, plain-text output with exit 2 or higher also denies, and only exit 1, a timeout, a
signal or empty output let the call through; a `python3` Gemini cannot find (exit 127) is
plain text from the shell, so it should deny rather than pass, but test that on your install.
Older releases and Gemini's published docs describe every non-zero code other than 2 as only
a warning, so do not rely on that difference. Gemini's hook `timeout` is in milliseconds
(Order Samurai writes `10000`). Gemini documents a fingerprint-and-warn step for *project*
hooks only; it documents no approval step for user-level hooks like this one, but that has not
been tested on a live install.

Known limit: when a JSON document inside an argument string cannot be decoded (trailing text
after it, or nesting too deep), only its raw text is scanned, so a pattern hidden by `\u`
escapes in that string is not caught (Cursor's guard has the same limit).

A `settings.json` that is not strict JSON (for example one with comments) is refused
untouched, and so is an install path containing `$`, which Gemini expands inside that file.
Older `hooks.enabled`, `hooks.disabled` and `hooks.notifications` keys are left as they are.
Order Samurai writes no secret-detector hook for Gemini.

**Before relying on Gemini CLI protection.** The registered command is resolved from the
environment Gemini CLI runs in. In a folder you work in (and have trusted), start Gemini, run a
harmless shell command and confirm it still works, then confirm a command containing a known
injection phrase is refused with Order Samurai's message.

### 2. Verify

```bash
samurai doctor
samurai doctor --live    # optional: about a minute
```

`--live` starts each tool you have (Claude Code, Codex, Gemini CLI, Grok Build) in a throwaway
folder, with a stand-in model on your own machine that asks for a command the guard must
block, and fails if the command runs. It uses no account and no quota. For Codex it uses the
approval you gave in `/hooks`, so it fails until you approve the hook. It can't test the Cursor
desktop app, or settings a project or an administrator adds on top.

Require `samurai doctor` to exit successfully and show registered hooks plus
`License Tier: FREE`. Missing hook registration is a failed installation, not an
expected healthy state. Doctor checks configuration and runs the packaged hook scripts
directly; verify supported hooks in your actual agent workflow before relying on protection.
For Codex, doctor reports "guard installed and working when run directly; Codex enforcement
not verified by doctor" plus what it can read about your `/hooks` approval: it cannot prove
Codex will run the hook.
For Cursor, doctor reports "guard installed and working when run directly; Cursor enforcement
not verified by doctor": it checks that the entries are present and unmodified and that the
guard answers Cursor-shaped payloads, but cannot prove Cursor runs the hook.
For Gemini CLI, doctor reports "guard installed and working when run directly; Gemini CLI
enforcement not verified by doctor": it checks the entry, that `hooksConfig` in your user
`settings.json` does not switch it off (project and system settings are not read), and that the
guard answers Gemini-shaped payloads with valid JSON, but it cannot prove Gemini CLI runs the
hook. Its line also carries the folder-trust note described above.

When a newer release is published, doctor (and the dashboard) also shows an
"Update available" line with the update command: rerun the installer. Updating keeps
`~/.samurai/license.json` and your settings. The check runs at most once a day, is silent
offline and never changes doctor's result; `SAMURAI_NO_UPDATE_CHECK=1` turns it off.

### 3. Launch the dashboard (optional)

```bash
cd dashboard-ui
npm install
npm run dev
```

Open `http://localhost:5173` for live Security metrics and active
reflexes; Pro adds the Bow, Brush and Arts pillars. The **Reports** tab lists reports written by `samurai audit` (full audit:
health checks, estimated agent spend, weekly telemetry) newest first; Free includes the
newest report, Pro the full history. The dashboard marks estimates and missing data
as such ([details](HONESTY_TABLE.md)).

That's it. Tool calls that contain known prompt-injection phrases are now blocked. On Claude
Code, known credentials in Bash and Read output are hidden from the model and logged to
`~/.claude/data/`. Grep results, `@` mentions and the output of a command that failed are not covered (`SAMURAI_HIDE_SECRETS=0`
logs without hiding). New phrasings can get through, and destructive commands are not blocked.

---

## Part 2 — Pro onboarding (upgrade any time)

Pro is a superset of Free — you keep everything above and add the other three pillars and full history. There
is nothing to reinstall; you activate a license key on an existing Free install.

### 1. Buy a license

Purchase the **$199 Pro Lifetime License** at
<https://jemakaib1.gumroad.com/l/sqwomh>. Checkout is handled by Gumroad and backed by
a **14-day 100% money-back guarantee** (see [TERMS.md](../TERMS.md) and [EULA.md](../EULA.md)).
You receive a license key immediately on your receipt and by email.

### 2. Activate

**New install: one command does both.** Run the installer. When it finishes it asks for
your key. Paste it (nothing appears while you paste; that is intentional) and press Enter:

```bash
curl -fsSL https://raw.githubusercontent.com/Gemkai/order-samurai/main/install.sh | bash
```

You should see `Order Samurai Pro activated (key ****ABCD)`. Press Enter instead to stay
on Free. A mistyped key is asked for again, up to three times.

**Already installed?** Run this and paste the key when asked (installed with the curl
one-liner: `python3 ~/.samurai/core/bin/samurai activate`; from a clone: `bin/samurai activate`):

```bash
samurai activate
```

(`samurai activate <key>` still works, but leaves the key in your shell history. For
scripts, set `SAMURAI_LICENSE_KEY`, or pipe it: `printf %s "$KEY" | samurai activate`.)

Headless installs (CI, Docker): the installer only asks when a terminal is attached. Set
`SAMURAI_LICENSE_KEY` to activate during install, or `SAMURAI_NO_PROMPT=1` (or
`samurai install --no-activate`) to skip the question, e.g. with `docker run -t` and no `-i`.

This validates the key online via Gumroad, registers this machine, and writes your
entitlement to `~/.samurai/license.json`. After that it is an **offline perpetual**
license: the Pro features work with no network connection on this machine.

Confirm it took:

```bash
samurai license
```

You should see `Order Samurai — PRO tier` with your machine name and activation date.
`samurai doctor` will now show `License Tier: PRO`.

### 3. Use the Pro features

- **Agents**: the dashboard's command buttons start one of eight agents (`samurai agents` lists
  them). An agent runs in the coding tool you have: Claude Code, Codex, Gemini CLI or Grok
  Build, under your own account and quota with that provider. It uses the first one it finds;
  `samurai agents use <tool>` picks one, and a picked tool is never swapped for another. The
  agent can read files but not change them. It returns a report, and a fix is saved as a patch
  for your review. Applying a patch with `bin/review_pending_patch.py` needs an install that is
  a git checkout; the standard download is not one, so there use the patch as a guide. The
  Security pillar's agents are in Free.
- **The rival**: a second tool from another company tries to refute each finding in an agent's
  report and marks it confirmed, refuted or suspect. It is off until you turn it on, on the
  dashboard's Overview or with `samurai agents rival auto` (or name one tool), because the
  report and its evidence then also go to that second provider, under your own account and quota. It needs
  two of the four tools, both signed in. With only one, or when the rival fails, the report
  says "No independent check". A patch whose finding was refuted is kept next to the report
  instead of in your review queue. `samurai agents rival off` stops it.
- **The rival with one tool and an OpenAI API key**: `samurai agents rival openai` sends the report
  and its evidence straight to OpenAI's API instead of to a second tool. OpenAI bills each check to
  your key; the most it should cost is shown before the check, and the tokens used after it. It
  gets only that text and can't open files, so it may answer "suspect" more often. It doesn't check
  reports written by Codex, which runs the same company's models, and `auto` never uses your key.
  Make a key just for this, with a monthly spending limit. Save it in the macOS keychain with
  `security add-generic-password -a "$USER" -s order-samurai-openai -w` (it asks for the key), on
  Linux with `secret-tool store --label="Order Samurai" service order-samurai-openai`, or set
  `OPENAI_API_KEY`. Order Samurai never writes the key to a file.
- **Who pays for an agent run**: the account your tool is signed in to. If `ANTHROPIC_API_KEY` is
  set, Claude Code bills agent runs to that key even if you have a subscription; the run says so.
- **Bow, Brush and Arts pillars** and the full report history: open the dashboard (Part 1).
- **Repair review**: inspect staged patches and their validation evidence before explicitly
  approving and applying a change. A Pro license does not authorize
  unattended LLM-generated repair.

### Moving to a new machine / refunds

- **Activation limit**: one license key activates Pro on up to 3 machines. Each
  `samurai activate` that succeeds uses a seat, including re-activating the same machine
  after a reinstall. A key that has used all 3 seats is refused before it can use another.
- **New machine**: run `samurai deactivate` on the old machine, then `samurai activate` on
  the new one. `samurai deactivate` turns Pro off locally but does not free the seat
  (Gumroad counts activations, and only the seller can lower that count). If you have
  used all 3 seats, email `support@agentica-llc.biz` with your Gumroad receipt and the
  count will be reset.
- **Refund** (within 14 days): contact the seller through your Gumroad receipt or
  email `support@agentica-llc.biz`. Deactivate the local entitlement after a refund.
  Activation rejects a refunded key. An activated machine then re-checks the key at
  most once a day until the first successful check after the 21-day refund window,
  and reverts to Free when the provider reports a refund; a network failure never
  revokes. `samurai license`
  shows the local state (re-checking first if a daily check is due), and
  `samurai license --refresh` checks now.

---

## How the licensing works (transparency)

The key is verified at `samurai activate` time, then re-checked at most once a day
(no activation is used, and a network failure never revokes) until the first
successful check after the 21-day refund window. If the machine is offline then, the
daily re-checks continue until one succeeds. After that the entitlement settles and
Order Samurai does not phone home to check your license again unless you run
`samurai license --refresh`. The entitlement lives in `~/.samurai/license.json` and every
Pro feature reads that file locally. The gate is
**fail-closed**: a missing, malformed, inactive, or refunded entitlement always falls back
to Free. The single source of truth is `agentica_core/licensing.py` (Python) and
`api/src/licensing.ts` (the dashboard API) — both read the same file.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `samurai: command not found` | Run from the repo: `./bin/samurai <cmd>`, or add `bin/` to your `PATH`. |
| `samurai doctor` shows *Hook Registration* FAIL | Run `samurai install` (registers the hooks); re-run doctor. |
| Doctor says *registration mismatch* | The hook in your config no longer matches what `samurai install` wrote (edited, moved ambiguously or removed). Doctor did not run it. Restore it or run `samurai install`. |
| Doctor says *no trust record — approve in Codex /hooks* | Open Codex, run `/hooks` and approve the Order Samurai hook. Codex skips it until you do. |
| `samurai uninstall` refuses to remove the Codex hook | Removing it would shift the hooks after it, and Codex would ask you to re-approve them. Run `samurai uninstall --force` to remove it anyway. |
| `samurai activate` says "license key invalid" | Copy the key again from your Gumroad receipt (the Copy button avoids stray spaces) and paste it when asked. Refunded keys are rejected. |
| The key prompt shows nothing when I paste | Expected: input is hidden. Paste once and press Enter. |
| Installer did not ask for a key | It only asks in a terminal. Run `samurai activate` afterwards. |
| Legacy `REFLEX_AUTO_APPLY=true` setting | Remove it. Auto-apply is retired on both tiers; review staged patches before explicitly approving a repair. |
| Want to remove everything | `samurai uninstall` (add `--keep-data` to preserve `~/.samurai`). |

---

## Feedback & support

One address for questions, bug reports, refunds and feedback: **support@agentica-llc.biz**.
`samurai doctor` and the installer print it at the end of their output.

---

## Reference

- Install / CLI: [README.md](../README.md)
- What is and isn't protected: [docs/THREAT_MODEL.md](THREAT_MODEL.md)
- Metric provenance: [docs/HONESTY_TABLE.md](HONESTY_TABLE.md)
- Terms & refunds: [TERMS.md](../TERMS.md) · [EULA.md](../EULA.md)
- Privacy (zero telemetry): [PRIVACY.md](../PRIVACY.md)
