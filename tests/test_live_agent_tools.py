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
