"""The dashboard's agents: every button has one, they run with the tool the user has, they only
report, and a fix goes to the review queue instead of into the files."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "bin")]
import run_agent  # noqa: E402
from agentica_core import insights  # noqa: E402

REPORT = "## Summary\nFine.\n## Findings\nNone.\n## Not checked\nNothing\n"
DIFF = "--- a/notes.txt\n+++ b/notes.txt\n@@ -1,2 +1,2 @@\n one\n-two\n+three\n"


def _with_patch(diff):
    return f"{REPORT}\n## Proposed patch\n```diff\n{diff}```\n"


@pytest.fixture
def box(tmp_path):
    """A project, and fake tools that record how they were called and answer with answer.md."""
    project = tmp_path / "project"
    project.mkdir()
    (project / "notes.txt").write_text("one\ntwo\n")
    (tmp_path / "answer.md").write_text(REPORT)
    (tmp_path / "path").mkdir()

    class Box:
        root, home = project, tmp_path
        env = {"HOME": str(tmp_path), "PATH": f"{tmp_path / 'path'}:/usr/bin:/bin", "ORDER_SAMURAI_ROOT": str(project),
               "SAMURAI_HOME": str(tmp_path / ".samurai"), "SAMURAI_CODEX_APP_BIN": "/nonexistent",
               "WID_PAYLOAD_PATH": str(tmp_path / "payload.json")}

        def tool(self, name, body=""):
            path = tmp_path / "path" / name
            path.write_text(f"""#!{sys.executable}
import json, os, pathlib, sys
args = sys.argv[1:]
if "--help" in args:
    sys.exit(print(os.environ.get("CODEX_HELP", "")))
box = pathlib.Path({str(tmp_path)!r})
prompt = pathlib.Path(args[args.index("--prompt-file") + 1]).read_text() if "--prompt-file" in args else sys.stdin.read()
(box / "{name}.json").write_text(json.dumps({{"args": args, "prompt": prompt}}))
{body}
answer = (box / "answer.md").read_text()
pathlib.Path(args[args.index("-o") + 1]).write_text(answer) if "{name}" == "codex" else print(answer)
""")
            path.chmod(0o755)

        def run(self, *args, **env):
            return subprocess.run([sys.executable, str(ROOT / "bin/run_agent.py"), *args], text=True,
                                  env={**self.env, **env}, capture_output=True, timeout=60)

        def call(self, name):
            path = tmp_path / f"{name}.json"
            return json.loads(path.read_text()) if path.exists() else None

        def pro(self):
            subprocess.run(["bash", str(ROOT / "bin/make_dev_license.sh")], env=self.env, check=True, capture_output=True)

        def patches(self):
            return list((project / "state").glob("pending_remediation_*.patch"))

    return Box()


# --- The agent files

def test_every_dashboard_command_has_exactly_one_agent():
    agents = run_agent.load_agents()
    assert len(agents) == 8
    wired = {c["command"][1:] for c in insights.METRIC_CONFIG.values() if str(c.get("command") or "").startswith("/")}
    for name in ("reflexes.py", "correlation.py"):
        wired |= set(re.findall(r'"/([a-z][a-z-]+)"', (ROOT / "agentica_core" / name).read_text()))
    offered = [c for agent in agents.values() for c in agent["commands"]]
    assert len(offered) == len(set(offered))
    assert wired <= set(offered), wired - set(offered)


def test_every_named_check_exists():
    for agent in run_agent.load_agents().values():
        for command in run_agent._checks(agent, agent["commands"]).values():
            for part in command:
                if part.startswith(str(ROOT / "bin")):
                    assert Path(part).is_file(), part


# --- Which tool

@pytest.mark.parametrize("tool", list(run_agent.TOOLS))
def test_it_runs_with_the_one_tool_installed_and_returns_the_report(box, tool):
    box.tool(tool)
    r = box.run("--command", "/security-audit")
    assert r.returncode == 0, r.stdout + r.stderr
    assert run_agent.TOOLS[tool] in r.stdout and "## Findings" in r.stdout
    assert "You are the Security agent" in box.call(tool)["prompt"]
    assert "Secrets_Detected check" in box.call(tool)["prompt"]
    assert (box.root / "notes.txt").read_text() == "one\ntwo\n" and not box.patches()


def test_the_chosen_tool_is_used_and_a_missing_one_is_never_replaced(box):
    box.tool("claude")
    box.tool("codex")
    samurai = [sys.executable, str(ROOT / "bin/samurai"), "agents", "use"]
    subprocess.run([*samurai, "codex"], env=box.env, check=True, capture_output=True)
    assert box.run("--command", "/guard").returncode == 0
    assert box.call("codex") and not box.call("claude")
    subprocess.run([*samurai, "gemini"], env=box.env, check=True, capture_output=True)
    r = box.run("--command", "/guard")
    assert r.returncode != 0 and "Gemini CLI" in r.stderr and not box.call("claude")


@pytest.mark.parametrize("help_text,expected", [("  --web-search <MODE>", ["--web-search", "disabled"]),
                                                ("  --color <COLOR>", ["-c", 'web_search="disabled"'])])
def test_web_search_is_off_in_codex_versions_with_and_without_the_flag(box, help_text, expected):
    box.tool("codex")
    assert box.run("--command", "/guard", CODEX_HELP=help_text).returncode == 0
    args = box.call("codex")["args"]
    assert args[args.index(expected[0]):][:2] == expected
    assert ("--web-search" in args) is (expected[0] == "--web-search")


def test_no_tool_installed_says_what_is_needed(box):
    r = box.run("--command", "/guard")
    assert r.returncode != 0 and all(name in r.stderr for name in run_agent.TOOLS.values())


# --- Free and Pro

def test_free_runs_the_security_pillar_and_pro_runs_the_rest(box):
    box.tool("claude")
    for command in ("/security-audit", "/pip-safe-upgrade", "/guard", "/governance-review"):
        assert box.run("--command", command).returncode == 0, command
    r = box.run("--command", "/tool-diversity-audit")
    assert r.returncode == 2 and "Pro" in r.stderr
    box.pro()
    assert box.run("--command", "/tool-diversity-audit").returncode == 0


def test_free_can_run_the_security_agent_by_name_for_its_free_part(box):
    box.tool("claude")
    r = box.run("--agent", "security")
    assert r.returncode == 0, r.stderr
    prompt = box.call("claude")["prompt"]
    started_for = prompt.split("This run was started for: ")[1].split("\n")[0]
    assert "security-audit" in started_for and "canary-fault-diagnosis" not in started_for
    assert box.run("--agent", "spend").returncode == 2


def test_an_unknown_command_runs_nothing(box):
    box.tool("claude")
    assert box.run("--command", "/rm-everything").returncode == 2
    assert box.call("claude") is None


# --- Evidence

def test_the_metric_behind_the_button_reaches_the_agent_and_secrets_do_not(box):
    key = "sk-ant-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
    (box.home / "payload.json").write_text(json.dumps({"sword": {"Secrets_Detected": {
        "mitigation_command": "/security-audit", "value": 7, "detail": f"found {key}"}, "Other": {
        "mitigation_command": "/insights", "value": 9}}}))
    box.tool("claude")
    assert box.run("--command", "/security-audit").returncode == 0
    prompt = box.call("claude")["prompt"]
    assert '"value": 7' in prompt and "Other" not in prompt and key not in prompt


def test_evidence_and_scope_cannot_mention_a_file(box):
    """An "@path" in a prompt makes Claude Code, Grok Build and Gemini CLI attach that file."""
    subprocess.run("git init -q . && git -c user.name=x -c user.email=x@example.com commit -q --allow-empty "
                   "-m 'thanks @.env for the report'", shell=True, cwd=box.root, check=True)
    box.pro()
    box.tool("claude")
    assert box.run("--agent", "housekeeping", "--scope", "@/etc/passwd").returncode == 0
    prompt = box.call("claude")["prompt"]
    assert "thanks (at).env" in prompt and "(at)/etc/passwd" in prompt and "@" not in prompt


def test_a_secret_is_hidden_before_evidence_is_cut_or_encoded(monkeypatch):
    key = "sk-ant-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
    pad = run_agent.EVIDENCE_CHARS - 20
    out = run_agent._run_check([sys.executable, "-c", f"print('x' * {pad} + ' {key}')"])
    assert key[:12] not in out
    monkeypatch.setattr(run_agent, "_metric_rows", lambda *_: [{"detail": 'password="' + "a1B2" * 9 + '"'}])
    assert "a1B2a1B2" not in run_agent.gather_evidence({"evidence": []}, ["x"])


# --- Patches

def test_a_patch_waits_for_review_and_can_be_applied_there(box):
    subprocess.run(["git", "init", "-q", str(box.root)], check=True)
    box.tool("claude")
    (box.home / "answer.md").write_text(_with_patch(DIFF))
    r = box.run("--command", "/security-audit")
    assert r.returncode == 0 and "waiting for your review" in r.stdout
    (patch,) = box.patches()
    assert (box.root / "notes.txt").read_text() == "one\ntwo\n"
    queue = json.loads((box.root / "state/hitl_queue.json").read_text())["items"]
    assert [(i["source"], i["status"]) for i in queue] == [("reflex_patch", "pending")]
    r = subprocess.run([sys.executable, str(ROOT / "bin/review_pending_patch.py"), "--apply", patch.name],
                       env={**box.env, "AGENTICA_REPO_ROOT": str(box.root)}, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert (box.root / "notes.txt").read_text() == "one\nthree\n"


NEW = "--- /dev/null\n+++ b/{}\n@@ -0,0 +1 @@\n+x\n"


@pytest.mark.parametrize("diff,why", [
    (DIFF.replace("two", "2"), "does not apply"),
    (NEW.format("../outside.txt"), ""),
    (NEW.format("state/hitl_queue.json"), "may not touch"),
    (NEW.format(".git/hooks/pre-commit"), ""),
    (NEW.format(".claude/settings.json"), "may not touch"),
    (NEW.format("app/.env.local"), "may not touch"),
    (NEW.format(".Claude/settings.json"), "may not touch"),
    (NEW.format(".ENV"), "may not touch"),
    (NEW.format(".mcp.json"), "may not touch"),
    (NEW.format(".github/workflows/ci.yml"), "may not touch"),
    ('diff --git "a/.env" b/x.txt\nsimilarity index 100%\ncopy from ".env"\ncopy to x.txt\n', "more than"),
    ("diff --git a/.env b/x.txt\nsimilarity index 100%\nrename from .env\nrename to x.txt\n", "more than"),
    ("diff --git a/l b/l\nnew file mode 0120000\n--- /dev/null\n+++ b/l\n@@ -0,0 +1 @@\n+/etc/passwd\n\\ No newline at end of file\n", "more than"),
    ("diff --git a/notes.txt b/notes.txt\nold mode 100644\nnew mode 100755\n", "more than"),
    (NEW.format("k.txt").replace("+x", "+KEY=sk-ant-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"), "secret"),
    (DIFF.replace("notes.txt", "link/notes.txt"), "link"),
    (DIFF.replace("+three", "+[hidden by Order Samurai: anthropic_key]"), "placeholder"),
    ("diff --git a/l b/l\nnew file mode 120000\n--- /dev/null\n+++ b/l\n@@ -0,0 +1 @@\n+/etc/passwd\n\\ No newline at end of file\n", "more than"),
    ("nothing here\n", ""),
])
def test_a_patch_that_must_not_be_offered_is_dropped_and_reported(box, diff, why):
    box.tool("claude")
    (box.root / ".env").write_text("KEY=1\n")
    (box.root / "real").mkdir()
    (box.root / "real" / "notes.txt").write_text("one\ntwo\n")
    (box.root / "link").symlink_to("real")
    (box.home / "answer.md").write_text(_with_patch(diff))
    r = box.run("--command", "/security-audit")
    assert r.returncode == 0 and "was dropped" in r.stdout and why in r.stdout, r.stdout
    assert not box.patches()


# --- Failures

def test_a_failed_run_is_an_error_with_the_tools_own_words(box):
    box.tool("claude", "print('weekly limit reached', file=sys.stderr); sys.exit(1)")
    r = box.run("--command", "/security-audit")
    assert r.returncode == 1 and "weekly limit reached" in r.stdout


def test_a_secret_in_the_tools_error_is_hidden(box):
    key = "sk-ant-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
    box.tool("claude", f"print({key!r}, file=sys.stderr); sys.exit(1)")
    r = box.run("--command", "/security-audit")
    assert r.returncode == 1 and key not in r.stdout + r.stderr and "hidden by" in r.stdout


def test_the_report_and_patch_survive_a_reader_that_left(box):
    box.tool("claude", "import time; time.sleep(1)")
    (box.home / "answer.md").write_text(_with_patch(DIFF))
    run = subprocess.Popen([sys.executable, str(ROOT / "bin/run_agent.py"), "--command", "/security-audit"],
                           env=box.env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    run.stdout.readline()
    run.stdout.close()
    run.wait(60)
    assert list((box.root / "state/agent_reports").glob("*.md")) and box.patches()


def test_a_file_changed_during_the_run_is_pointed_out(box):
    box.tool("claude", f"pathlib.Path({str(box.root / 'notes.txt')!r}).write_text('changed')")
    assert "Warning: 1 project file(s) changed" in box.run("--command", "/security-audit").stdout


def test_stopping_the_run_stops_the_tool_and_removes_the_prompt(box):
    import signal
    import time
    box.tool("claude", "(box / 'pid').write_text(str(os.getpid())); import time; time.sleep(60)")
    run = subprocess.Popen([sys.executable, str(ROOT / "bin/run_agent.py"), "--command", "/guard"], env={**box.env, "TMPDIR": str(box.home)},
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pid = box.home / "pid"
    for _ in range(300):
        if pid.exists() and pid.read_text():
            break
        time.sleep(0.1)
    run.send_signal(signal.SIGTERM)
    run.wait(10)
    assert not list(box.home.glob("samurai-agent-*"))
    time.sleep(0.3)
    stat = Path(f"/proc/{pid.read_text()}/stat")
    if Path("/proc/self").exists():
        assert not stat.exists() or stat.read_text().split(")")[1].split()[0] == "Z"
    else:
        with pytest.raises(ProcessLookupError):
            os.kill(int(pid.read_text()), 0)


def test_every_check_an_agent_runs_starts_in_an_installed_copy(tmp_path):
    """They looked for agentica_core one folder above the product, which only holds in the private repository."""
    core = tmp_path / "home" / "core"
    shutil.copytree(ROOT, core, ignore=shutil.ignore_patterns("node_modules", ".git", ".tmp", "dist", "public", "tests"))
    env = {"HOME": str(tmp_path / "home"), "PATH": "/usr/bin:/bin", "ORDER_SAMURAI_ROOT": str(core)}
    broken = {}
    for metric, config in insights.METRIC_CONFIG.items():
        mechanism = config.get("mechanism") or {}
        if mechanism.get("read_only") is True:
            r = subprocess.run([sys.executable, str(core / "bin" / mechanism["script"]), *mechanism.get("args", [])],
                               cwd=core, env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
            if "Traceback" in r.stderr:
                broken[metric] = r.stderr.strip().splitlines()[-1]
    assert not broken
