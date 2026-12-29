"""If the guard itself fails, the call is blocked, for every harness that lets a crashed hook through.

Codex, Gemini CLI and Grok Build proceed on any exit code but 2 (and Codex and Gemini also on an
exit 2 that prints nothing to stderr), so each case checks both the code and the message."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from importlib.machinery import SourceFileLoader  # noqa: E402
import importlib.util  # noqa: E402

BENIGN = {"tool_name": "Bash", "tool_input": {"command": "true"}}


def _cli():
    loader = SourceFileLoader("samurai_fail_closed", str(ROOT / "bin/samurai"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


CLI = _cli()
SHELL_HARNESSES = ["claude", "codex", "gemini", "grok"]


def _command(harness, root):
    group = dict(CLI.hook_definitions(harness, root))
    (definition,) = [d for e, d in group.items() if e in ("PreToolUse", "BeforeTool")]
    return definition["hooks"][0]


def _run(command, stdin, tmp_path, path=None):
    env = {"HOME": str(tmp_path), "SAMURAI_ROOT": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1",
           "PATH": path if path is not None else f"{Path(sys.executable).parent}:/usr/bin:/bin"}
    return subprocess.run(["/bin/sh", "-c", command], input=stdin, env=env, cwd=tmp_path,
                          capture_output=True, text=True, timeout=20)


def _root_with(tmp_path, source):
    (tmp_path / "bin").mkdir(exist_ok=True)
    (tmp_path / "bin" / "prompt_injection_guard.py").write_text(source)
    return tmp_path


@pytest.mark.parametrize("harness", SHELL_HARNESSES)
@pytest.mark.parametrize("failure", ["crash", "syntax-error", "missing-script", "no-python"])
def test_a_guard_that_cannot_run_blocks_and_says_why(harness, failure, tmp_path):
    root = _root_with(tmp_path, {"syntax-error": "def ("}.get(failure, "raise RuntimeError('boom')"))
    if failure == "missing-script":
        (root / "bin" / "prompt_injection_guard.py").unlink()
    r = _run(_command(harness, root)["command"], json.dumps(BENIGN), tmp_path,
             path=str(tmp_path) if failure == "no-python" else None)
    assert r.returncode == 2
    assert r.stderr.strip()


@pytest.mark.parametrize("harness", SHELL_HARNESSES)
def test_the_real_guard_still_allows_an_ordinary_call(harness, tmp_path):
    r = _run(_command(harness, ROOT)["command"], json.dumps(BENIGN), tmp_path)
    assert r.returncode == 0, r.stderr


def test_a_stuck_guard_stops_itself_before_the_harness_would(tmp_path):
    source = (ROOT / "bin/prompt_injection_guard.py").read_text()
    limit = float(source.split("_SELF_LIMIT_S = ")[1].split("\n")[0])
    assert limit < CLI.GUARD_TIMEOUT_S
    stuck = source.replace(f"_SELF_LIMIT_S = {limit}", "_SELF_LIMIT_S = 0.5").replace(
        "def _scan(payload: dict, harness: str | None) -> tuple[int, str]:",
        "def _scan(payload, harness):\n    re.match(r'(a+)+$', 'a' * 60 + 'b')\n\n\ndef _unused(payload, harness):")
    assert "_unused" in stuck
    r = _run(_command("codex", _root_with(tmp_path, stuck))["command"], json.dumps(BENIGN), tmp_path)
    assert r.returncode == 2
    assert r.stderr.strip()


def test_claude_is_told_to_block_when_the_hook_fails():
    assert _command("claude", ROOT)["onFailure"] == "block"


def test_a_grok_payload_is_scanned_and_blocked(tmp_path):
    attack = "jail" + "break"
    for name, tool_input in (("run_terminal_command", {"command": f"echo {attack}"}),
                             ("write", {"file_path": "x", "content": attack}),
                             ("linear__save_issue", {"issue": {"title": attack}})):
        payload = {"hookEventName": "pre_tool_use", "hook_event_name": "PreToolUse",
                   "toolName": name, "toolInput": tool_input}
        r = _run(_command("grok", ROOT)["command"], json.dumps(payload), tmp_path)
        assert (r.returncode, bool(r.stderr.strip())) == (2, True), name


def test_input_grok_cut_short_is_blocked(tmp_path):
    payload = {"hook_event_name": "PreToolUse", "toolName": "write", "toolInput": {"content": "x"}, "toolInputTruncated": True}
    r = _run(_command("grok", ROOT)["command"], json.dumps(payload), tmp_path)
    assert r.returncode == 2 and "too large" in r.stderr


def test_codex_and_grok_matchers_cover_mcp_tools():
    import re
    codex, grok = CLI.CODEX_GUARD_MATCHER, CLI.GROK_GUARD_MATCHER
    assert all(re.search(codex, t) for t in ("Bash", "apply_patch", "mcp__github__create_issue"))
    assert all(re.search(grok, t) for t in ("run_terminal_command", "search_replace", "write", "linear__save_issue"))
    assert not re.search(grok, "read_file")


def test_grok_hook_goes_to_its_own_folder(tmp_path):
    (tmp_path / "path").mkdir()
    grok = tmp_path / "path" / "grok"
    grok.write_text("#!/bin/sh\n")
    grok.chmod(0o755)
    env = {"HOME": str(tmp_path), "PATH": f"{tmp_path / 'path'}:/usr/bin:/bin", "SAMURAI_NO_PROMPT": "1",
           "SAMURAI_HOME": str(tmp_path / ".samurai"), "SAMURAI_ROOT": str(ROOT),
           "SAMURAI_CODEX_APP_BIN": "/nonexistent", "SAMURAI_APPLICATIONS_DIR": str(tmp_path), "SAMURAI_NO_UPDATE_CHECK": "1"}
    cli = [sys.executable, str(ROOT / "bin/samurai")]
    r = subprocess.run([*cli, "install"], env=env, capture_output=True, text=True, timeout=20)
    assert r.returncode == 0, r.stdout + r.stderr
    config = tmp_path / ".grok" / "hooks" / "order-samurai.json"
    (group,) = json.loads(config.read_text())["hooks"]["PreToolUse"]
    assert "prompt_injection_guard.py" in group["hooks"][0]["command"]
    assert group["hooks"][0]["timeout"] == 10  # Grok's own default is 5 s
    r = subprocess.run([*cli, "uninstall"], env=env, capture_output=True, text=True, timeout=20)
    assert r.returncode == 0, r.stdout + r.stderr
    assert not config.exists()


@pytest.mark.parametrize("harness", ["claude", "codex", "gemini"])
def test_the_previous_release_hook_is_recognised_for_upgrade(harness, tmp_path):
    known = CLI._known_definitions(harness, [str(tmp_path)])
    groups = [g for groups in known.values() for g in groups]
    assert any(g["hooks"][0]["command"].endswith(("prompt_injection_guard.py", "--gemini")) for g in groups)
