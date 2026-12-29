"""Secrets in Bash and Read output are replaced before Claude Code's model sees them."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "bin/secret_scrubber_realtime.py"
KEY = "sk-ant-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
PEM = "-----BEGIN " + "PRIVATE KEY-----\n" + "\n".join("QUJDRE" * 10 + str(i) for i in range(6))


def bash(stdout, stderr=""):
    return {"stdout": stdout, "stderr": stderr, "interrupted": False, "isImage": False}


def read(content):
    return {"type": "text", "file": {"filePath": "/w/.env", "content": content, "numLines": 3,
                                     "startLine": 1, "totalLines": 3}}


def run(response, tmp_path, tool="Bash", script=HOOK, **env):
    r = subprocess.run([sys.executable, str(script)], text=True, capture_output=True, timeout=20, cwd=tmp_path,
                       input=json.dumps({"hook_event_name": "PostToolUse", "tool_name": tool,
                                         "tool_input": {}, "tool_response": response}),
                       env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "SAMURAI_ROOT": str(tmp_path), **env})
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)["hookSpecificOutput"] if r.stdout.strip() else None


@pytest.mark.parametrize("tool,response", [("Bash", bash(f"a\nKEY={KEY}\nb")), ("Bash", bash("", KEY)),
                                           ("Read", read(f"a\nKEY={KEY}\nb"))])
def test_the_key_is_gone_and_the_rest_and_the_shape_stay(tool, response, tmp_path):
    out = run(response, tmp_path, tool)
    assert KEY not in json.dumps(out)
    assert out["hookEventName"] == "PostToolUse"
    expected = json.loads(json.dumps(response).replace(KEY, "[hidden by Order Samurai: anthropic_key]"))
    assert out["updatedToolOutput"] == expected
    assert "placeholder" in out["additionalContext"]


@pytest.mark.parametrize("text,secret,kept", [
    (f"{PEM}\n-----END " + "PRIVATE KEY-----\nnext line", "QUJDRE", "next line"),
    (PEM, "QUJDRE", ""),  # cut off before the END line
    ('password = "' + "Zx9_" * 10 + '"', "Zx9_", "password = "),
    ("postgres://" + "bob:hunter22@db.example.com/app", "hunter22", ""),
])
def test_each_kind_of_secret(text, secret, kept, tmp_path):
    shown = run(bash(text), tmp_path)["updatedToolOutput"]["stdout"]
    assert secret not in shown and kept in shown


@pytest.mark.parametrize("text", ["README.md\nsrc", "inet 192.168.1.23 netmask 0xffffff00", ""])
def test_ordinary_output_and_private_addresses_are_left_alone(text, tmp_path):
    assert run(bash(text), tmp_path) is None


def test_the_setting_goes_back_to_logging_only(tmp_path):
    assert run(bash(KEY), tmp_path, SAMURAI_HIDE_SECRETS="0") is None
    assert (tmp_path / ".claude/data/secret_scrubber_realtime.jsonl").exists()


@pytest.mark.parametrize("fault", ["raise RuntimeError('boom')", "import time as t; t.sleep(30)"])
def test_output_that_could_not_be_checked_is_withheld(fault, tmp_path):
    (tmp_path / "bin").mkdir()
    script = tmp_path / "bin" / HOOK.name
    source = HOOK.read_text().replace("_HIDE_LIMIT_S = 6.0", "_HIDE_LIMIT_S = 0.5")
    head = "def _replacement(response) -> dict | None:\n"
    assert head in source
    script.write_text(source.replace(head, head + f"    {fault}\n"))
    started = time.monotonic()
    out = run(bash("anything " + KEY), tmp_path, script=script)
    assert time.monotonic() - started < 5
    assert KEY not in json.dumps(out)
    assert "withheld" in out["updatedToolOutput"]["stdout"]


def test_an_image_is_not_altered(tmp_path):
    response = {"type": "image", "file": {"base64": "eyJ" + "a" * 60, "type": "image/png"}}
    out = run(response, tmp_path, "Read")
    assert out is None or out["updatedToolOutput"]["file"]["base64"] == response["file"]["base64"]


def test_the_guard_refuses_to_write_a_placeholder_over_the_real_value(tmp_path):
    marker = run(bash(KEY), tmp_path)["updatedToolOutput"]["stdout"]
    r = subprocess.run([sys.executable, str(ROOT / "bin/prompt_injection_guard.py")], text=True, capture_output=True,
                       input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": ".env", "content": f"K={marker}"}}),
                       env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "SAMURAI_ROOT": str(tmp_path)}, timeout=20)
    assert r.returncode == 2 and "placeholder" in r.stderr


def test_a_slow_scan_for_the_log_never_costs_the_answer(tmp_path):
    source = HOOK.read_text()
    slow = source.replace("_LOG_LIMIT_S = 9.0", "_LOG_LIMIT_S = 1.0").replace(
        "    findings = _scan(text_to_scan, patterns_to_check)", "    time.sleep(30)\n    findings = []")
    assert slow.count("time.sleep(30)") == 1 and "_LOG_LIMIT_S = 1.0" in slow
    (tmp_path / "bin").mkdir()
    script = tmp_path / "bin" / HOOK.name
    script.write_text(slow)
    started = time.monotonic()
    assert KEY not in json.dumps(run(bash(KEY), tmp_path, script=script, PYTHONPATH=str(ROOT / "bin")))
    assert time.monotonic() - started < 10


def test_a_notebook_that_could_not_be_checked_is_withheld():
    sys.path.insert(0, str(ROOT / "bin"))
    import secret_scrubber_realtime as hook
    cells = {"type": "notebook", "file": {"cells": [{"cell_type": "code", "source": KEY}]}}
    assert KEY not in json.dumps(hook._withhold(cells))
