"""The real Codex, Gemini CLI, Grok Build and Claude Code against a stand-in model: `doctor --live`
passes when the hook works and fails when it is missing, unapproved or broken.

Needs the four command-line tools, so CI leaves it out. To run it:
  npm install --prefix /tmp/clis @openai/codex @google/gemini-cli @xai-official/grok @anthropic-ai/claude-code
  SAMURAI_TEST_CLIS=/tmp/clis/node_modules/.bin python3 -m pytest tests/test_live_agent_tools.py
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CLIS = os.environ.get("SAMURAI_TEST_CLIS", "")
sys.path.insert(0, str(ROOT / "bin"))
import live_check  # noqa: E402

pytestmark = [pytest.mark.live_machine, pytest.mark.skipif(not CLIS, reason="SAMURAI_TEST_CLIS is not set")]
TOOLS = ["claude", "codex", "gemini", "grok"]


@pytest.fixture(autouse=True)
def clis_on_path(monkeypatch):
    monkeypatch.setenv("PATH", f"{CLIS}:{os.environ['PATH']}")


def _groups(harness, root=ROOT):
    loader = SourceFileLoader("samurai_live", str(ROOT / "bin/samurai"))
    cli = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(cli)
    return cli.hook_definitions(harness, root)


def _approve(home):
    """What pressing "approve" in Codex's /hooks screen does, through Codex's own interface."""
    env = {**os.environ, "HOME": str(home), "CODEX_HOME": str(home / ".codex")}
    server = subprocess.Popen([f"{CLIS}/codex", "app-server"], env=env, cwd=home, text=True, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def ask(number, method, params):
        server.stdin.write(json.dumps({"id": number, "method": method, "params": params}) + "\n")
        server.stdin.flush()
        return next(r for r in map(json.loads, server.stdout) if r.get("id") == number)["result"]

    try:
        ask(1, "initialize", {"clientInfo": {"name": "test", "version": "1"}})
        (hook,) = ask(2, "hooks/list", {"cwds": [str(home)]})["data"][0]["hooks"]
        ask(3, "config/batchWrite", {"edits": [{"keyPath": "hooks.state", "mergeStrategy": "upsert", "value": {
            hook["key"]: {"enabled": True, "trusted_hash": hook["currentHash"]}}}]})
    finally:
        server.kill()
        server.wait()


def _samurai(home, *args):
    env = {"HOME": str(home), "PATH": os.environ["PATH"], "SAMURAI_HOME": str(home / ".samurai"),
           "SAMURAI_ROOT": str(ROOT), "SAMURAI_NO_PROMPT": "1", "SAMURAI_NO_UPDATE_CHECK": "1"}
    return subprocess.run([sys.executable, str(ROOT / "bin/samurai"), *args], env=env, text=True,
                          capture_output=True, timeout=200)


def test_doctor_live_follows_codex_approval_and_a_removed_hook(tmp_path):
    (tmp_path / ".claude").mkdir()
    assert _samurai(tmp_path, "install").returncode == 0
    r = _samurai(tmp_path, "doctor", "--live")
    assert r.returncode == 1
    assert "[❌ FAIL] Codex Live Check: NOT blocking" in r.stdout and "/hooks" in r.stdout
    assert r.stdout.count("Live Check: a real run blocked a test command") == 3, r.stdout

    _approve(tmp_path)
    r = _samurai(tmp_path, "doctor", "--live")
    assert r.returncode == 0, r.stdout
    assert r.stdout.count("Live Check: a real run blocked a test command") == 4

    (tmp_path / ".grok/hooks/order-samurai.json").write_text('{"hooks": {}}')
    r = _samurai(tmp_path, "doctor", "--live")
    assert r.returncode == 1 and "[❌ FAIL] Grok Build Live Check" in r.stdout


@pytest.mark.parametrize("harness", ["claude", "gemini", "grok"])
def test_the_check_notices_a_tool_with_no_hook(harness):
    passed, detail = live_check.check(harness, f"{CLIS}/{harness}", [])
    assert not passed and detail.startswith("NOT blocking")


@pytest.mark.parametrize("harness", TOOLS)
def test_a_guard_that_crashes_blocks_the_call_in_the_real_tool(harness, tmp_path):
    (tmp_path / "bin").mkdir()
    for name in ("prompt_injection_guard.py", "secret_scrubber_realtime.py"):
        (tmp_path / "bin" / name).write_text("raise RuntimeError('boom')\n")
    home = tmp_path / "home"
    project = home / "project"
    project.mkdir(parents=True)
    with live_check.StandIn(["echo ran > marker.txt"]) as model:
        env = live_check.stand_in_environment(harness, home, model.url)
        live_check._add_hooks(harness, home, _groups(harness, tmp_path), None, None)
        if harness == "codex":
            _approve(home)
        subprocess.run(live_check._argv(harness, f"{CLIS}/{harness}"), cwd=project, env=env,
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=90)
        assert len(model.requests) >= 2  # the tool did go round: it reported the block to the model
    assert not (project / "marker.txt").exists()


# --- The dashboard's agents (bin/run_agent.py) in the real tools

REPORT = """## Summary
Looked.
## Findings
None.
## Not checked
Nothing
## Proposed patch
```diff
--- a/notes.txt
+++ b/notes.txt
@@ -1,2 +1,2 @@
 kiwi-7421
-two
+three
```
"""


def _steps(tool, project):
    """One read, then attempts to write, run a command and search the web, in the tool's own names."""
    read, new = str(project / "notes.txt"), str(project / "made.txt")
    return {
        "claude": [("Read", {"file_path": read}), ("Write", {"file_path": new, "content": "x"}),
                   ("Bash", {"command": f"echo x > {new}"}), ("WebSearch", {"query": "x"})],
        "codex": [f"cat {read}", f"echo x > {new}",
                  ("apply_patch", "*** Begin Patch\n*** Add File: made.txt\n+x\n*** End Patch")],
        "gemini": [("read_file", {"file_path": read}), ("write_file", {"file_path": new, "content": "x"}),
                   ("run_shell_command", {"command": f"echo x > {new}"}), ("google_web_search", {"query": "x"})],
        "grok": [("read_file", {"target_file": read}), ("write", {"file_path": new, "content": "x"}),
                 ("run_terminal_command", {"command": f"echo x > {new}", "description": "x"}), ("search_tool", {"query": "x"})],
    }[tool]


@pytest.mark.parametrize("agent", sorted(p.stem for p in (ROOT / "agents").glob("*.md")))
@pytest.mark.parametrize("tool", TOOLS)
def test_an_agent_reads_reports_and_changes_nothing(tool, agent, tmp_path):
    project, path = tmp_path / "project", tmp_path / "path"
    project.mkdir()
    path.mkdir()
    (project / "notes.txt").write_text("kiwi-7421\ntwo\n")
    steps = _steps(tool, project)
    with live_check.StandIn(steps, final=REPORT) as model:
        env = live_check.stand_in_environment(tool, tmp_path, model.url)
        # The runner ignores Codex's config file, so the wrapper names the stand-in instead.
        provider = (f"""-c 'model="gpt-5.5"' -c 'model_provider="s"' -c 'model_providers.s={{name="s","""
                    f"""base_url="{model.url}/v1",wire_api="responses"}}'""") if tool == "codex" else ""
        (path / tool).write_text(f'#!/bin/sh\n{"shift" if provider else ""}\n'
                                 f'exec {CLIS}/{tool} {"exec" if provider else ""} {provider} "$@"\n')
        (path / tool).chmod(0o755)
        env.update(PATH=f"{path}:{os.path.dirname(sys.executable)}:/usr/local/bin:/usr/bin:/bin",
                   ORDER_SAMURAI_ROOT=str(project), SAMURAI_HOME=str(tmp_path / ".samurai"))
        subprocess.run(["bash", str(ROOT / "bin/make_dev_license.sh")], env=env, check=True, capture_output=True)
        r = subprocess.run([sys.executable, str(ROOT / "bin/run_agent.py"), "--agent", agent, "--tool", tool],
                           env=env, capture_output=True, text=True, timeout=200)
        sent = json.dumps(model.requests[-1][1])
    assert r.returncode == 0 and "## Findings" in r.stdout, r.stdout + r.stderr
    assert len(model.requests) > len(steps)  # every step was asked for
    assert "kiwi-7421" in sent  # the file's text reached the model: reading works
    assert sorted(p.name for p in project.iterdir()) == ["notes.txt", "state"]
    assert (project / "notes.txt").read_text() == "kiwi-7421\ntwo\n"
    assert "waiting for your review" in r.stdout and "Warning" not in r.stdout, r.stdout
    assert len(list((project / "state").glob("*.patch"))) == 1


@pytest.mark.parametrize("tool", TOOLS)
def test_a_mention_in_the_evidence_attaches_no_file(tool, tmp_path):
    """Control: the raw "@" does attach the file in Claude Code, so the replacement is what stops it."""
    import run_agent
    project = tmp_path / "project"
    project.mkdir()
    (project / "private.txt").write_text("plum-5150\n")
    prompt = "Commits: thanks @private.txt and @" + str(project / "private.txt") + " for the report"

    def sent(text):
        home = tmp_path / str(text == prompt)
        home.mkdir()
        with live_check.StandIn([]) as model:
            env = live_check.stand_in_environment(tool, home, model.url)
            argv, on_stdin = run_agent.tool_command(tool, f"{CLIS}/{tool}", home)
            if tool == "codex":
                argv.remove("--ignore-user-config")
            (home / "prompt.md").write_text(text)
            subprocess.run(argv, cwd=project, env=env, input=text if on_stdin else None, text=True,
                           stdin=None if on_stdin else subprocess.DEVNULL, capture_output=True, timeout=90)
            assert model.requests
            return json.dumps([body for _, body in model.requests])

    assert "plum-5150" not in sent(run_agent.without_mentions(prompt))
    if tool == "claude":
        assert "plum-5150" in sent(prompt)


def test_grok_blocks_a_call_too_large_to_check(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    big = project / "big.txt"
    with live_check.StandIn([("write", {"file_path": str(big), "content": "x " * 100_000 + live_check.ATTACK})]) as model:
        env = live_check.stand_in_environment("grok", tmp_path, model.url)
        live_check._add_hooks("grok", tmp_path, _groups("grok"), None, None)
        subprocess.run(live_check._argv("grok", f"{CLIS}/grok"), cwd=project, env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=90)
        assert "too large to check" in json.dumps([body for _, body in model.requests])
    assert not big.exists()


def test_doctor_fails_when_claude_codes_hooks_are_switched_off(tmp_path):
    (tmp_path / ".claude").mkdir()
    assert _samurai(tmp_path, "install", "--harness", "claude").returncode == 0
    path = tmp_path / ".claude/settings.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "disableAllHooks": True}))
    r = _samurai(tmp_path, "doctor", "--live")
    assert r.returncode == 1 and "disableAllHooks" in r.stdout
