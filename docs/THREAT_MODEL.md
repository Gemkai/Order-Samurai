# Threat model

What Order Samurai protects, how, and what gets past it. It covers what `samurai install` turns on by
default, as of the version in [CHANGELOG.md](../CHANGELOG.md).

**In short:** it is a tripwire for known patterns, not a sandbox. It raises the cost of careless attacks and
accidents. It does not stop a determined attacker, and it should sit on top of your coding tool's own
permissions and sandbox, not replace them.

## What is being protected

Your source code, the credentials on your machine, and the actions your coding agent can take in your name.
The attacker is anyone who can put text in front of the agent (a web page, an issue, a dependency, a file in a
repository) or who can get it to run a command. Someone who already controls your user account is out of
scope: they can edit the hooks.

## The guards

G1 and G2 are on after `samurai install`; Codex also needs you to approve the hook once with `/hooks`. G3 to G5
only matter when you use the dashboard's agents and repairs.

| Guard | Where it runs | What it does | What gets past it |
|---|---|---|---|
| **G1. Injection guard** `bin/prompt_injection_guard.py` | Before shell, write and MCP calls; the exact list [differs by tool](ONBOARDING.md). Claude Code: Bash, Write, Edit, MultiEdit, WebFetch, not MCP | Blocks a call whose input contains one of 21 known phrases, such as "ignore previous instructions". Blocks if it fails itself. 9 vaguer phrases are only logged | Any other wording, other languages, encoded text. It reads what the agent is about to **do**, never the page, e-mail or tool result it just **read**. On Cursor, the 8-second self-stop relies on Cursor's own `failClosed` setting, which we have not tested |
| **G2. Secret detector** `bin/secret_scrubber_realtime.py` | Claude Code only, after Bash and Read | Logs known credential formats and hides them from the model | Unknown formats, Grep results, `@` mentions, output of failed commands, every other tool |
| **G3. Read-only agents** `bin/run_agent.py` | The dashboard's own agents | They get file-reading tools only (Codex: its read-only sandbox). They can't write, browse or use MCP | What they read goes to your model provider, and to a second one if you turn on the rival (Pro, off by default). With `rival openai` that is one API call on your key, without file access |
| **G4. Patch review** `bin/review_pending_patch.py` | Fixes proposed by those agents | A fix is saved as a file. Nothing is applied until you run the command | A bad patch that you approve |
| **G5. Repair gate** `api/src/reflex-engine.ts` | Repairs started by the dashboard | Asks an approval policy first. If that check errors, a skill that can change something does not run | Anything you start outside the dashboard |

## What it can't see: your coding tool's own app

Order Samurai runs inside your coding tool, as hooks on the calls the **agent** makes. It does not watch the
tool itself. If the vendor's app reads your hardware details, scans running programs or sends data home, no hook
runs, so nothing is blocked or logged. The same goes for a tampered update of that app.

This has happened. In December 2026, Claude Desktop shipped an undisclosed device check, known as "Umber Finch",
that Anthropic said was a fraud test and [then removed](https://www.macrumors.com/2026/12/29/anthropic-removes-claude-spyware/).
Order Samurai would not have caught it: it does not inspect app files, watch other programs or monitor network traffic.

To limit what a vendor's app can learn, run it in a virtual machine or on a separate computer, or use the
vendor's website instead of its desktop app. An outbound firewall shows which servers an app contacts, but it can't tell
one encrypted request from another to a server the app already uses.

## OWASP Top 10 for Agentic Applications (2026)

| Risk | Coverage | Guard | The gap |
|---|---|---|---|
| ASI01 Agent Goal Hijack | Partial | G1 | Known phrases in tool input only. Instructions hidden in fetched content are not seen |
| ASI02 Tool Misuse and Exploitation | **None** for your own agent | G3 to G5, for the product's agents only | `rm -rf`, `terraform destroy`, database wipes and force pushes are not blocked |
| ASI03 Identity and Privilege Abuse | Partial, Claude Code only | G2 | Hides some credentials from the model. Does not limit what the agent's own accounts may do |
| ASI04 Agentic Supply Chain Vulnerabilities | **None** | | New packages, MCP servers, plugins and skills are not checked before use |
| ASI05 Unexpected Code Execution | **None** | | The agent can run any code your tool lets it run |
| ASI06 Memory and Context Poisoning | **None** beyond G1's phrases | | Memory and instruction files are not checked when they are loaded |
| ASI07 Insecure Inter-Agent Communication | **None** | | Messages between agents are not signed or checked |
| ASI08 Cascading Failures | **None** for your own agent | G4, G5, for the product's repairs only | No spending cap and no stop switch for a runaway agent |
| ASI09 Human-Agent Trust Exploitation | **None** for your own agent | G4, for the product's proposed fixes only | Nothing checks what the agent tells you |
| ASI10 Rogue Agents | **None** | | Blocks and detections are logged on your machine. There is no behaviour monitoring, and nothing stops an agent from editing its own hook settings |

Source for the risk names: [OWASP GenAI Security Project](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications/), December 2025.

## Attack chains

[`state/kill_chain_taxonomy.json`](../state/kill_chain_taxonomy.json) lists 14 attack chains with their MITRE
ATT&CK techniques. **Two are partly detected** (13, prompt injection, by G1; 14, output exfiltration, by G2).
**Twelve are planned**: listed for reference, and no installed hook logs them. G2 may hide a credential that
an attack in chain 1 or 8 would expose, but it does not recognise the attack.

## The product itself

- **Installer:** the download's SHA-256 is checked, but the checksum comes from the same site, and releases are not signed. It catches a damaged download, not a compromised site.
- **Dashboard:** listens on this machine only (127.0.0.1) unless you change `DOJO_BIND_HOST`, and rejects requests from other web pages. Any program running as you can reach it.
- **Data:** no telemetry. Logs stay on your machine, and the text of a blocked call is redacted before it is logged.
- **Build:** every change runs CodeQL, a secret scan of the full git history and an npm advisory check. GitHub Actions are pinned to exact commits.

Found something this page gets wrong? [Report it privately](../SECURITY.md).
