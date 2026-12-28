"""The secret detector recognises the credential formats people actually leak.

Samples are assembled at runtime so no key-shaped literal is committed.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentica_core.verify_secrets import SECRET_PATTERNS, scan_text  # noqa: E402

BODY = "aB3dE5fG7hJ9kL1mN2pQ4rS6tU8vW0xY"
PEM_BODY = "\n".join([BODY * 2] * 6)


def _pem(kind: str) -> str:
    label = f"{kind} " if kind else ""
    return f"-----BEGIN {label}PRIVATE KEY-----\n{PEM_BODY}\n-----END {label}PRIVATE KEY-----"


LEAKS = {
    "aws_access_key": "aws_access_key_id=" + "AKIA" + "Q7ZR4WMN2KTB9XCD",
    "aws_access_key_sts": "ASIA" + "Q7ZR4WMN2KTB9XCD",
    "aws_secret_key": "aws_secret_access_key = " + (BODY + "/+Zz9Qw8"),
    "github_classic": "ghp_" + BODY + "Zz9Q",
    "github_oauth": "gho_" + BODY + "Zz9Q",
    "github_server": "ghs_" + BODY + "Zz9Q",
    "openai_project": "sk-" + "proj-" + BODY + "-" + BODY,
    "openai_service": "sk-" + "svcacct-" + BODY,
    "openai_legacy": "sk-" + BODY + "Zz9Qw8Er7Ty6Ui5O",
    "stripe_secret": "sk_" + "live_" + BODY,
    "stripe_restricted": "rk_" + "live_" + BODY,
    "slack_bot": "xox" + "b-123456789012-" + BODY,
    "pem_rsa": _pem("RSA"),
    "pem_pkcs8": _pem(""),
    "pem_openssh": _pem("OPENSSH"),
    "pem_ec": _pem("EC"),
    "pem_encrypted": _pem("RSA").replace(
        "-----\n", "-----\nProc-Type: 4,ENCRYPTED\nDEK-Info: AES-128-CBC,0123456789ABCDEF\n\n", 1),
    "quoted_password": '{"password": "' + BODY + 'Zz9Q"}',
}

HARMLESS = {
    "prose": "Rotate the AWS key, then the ghp_ token and the sk_live_ key.",
    "pem_mention": "Files that start with -----BEGIN RSA PRIVATE KEY----- are private keys.",
    "git_sha": "commit cb21351f0e4b5a6d7c8b9a0f1e2d3c4b5a697887",
    "css_class": "task-list-item sk-circle-fade-dot-animation-delay-container",
    "public_key": "-----BEGIN PUBLIC KEY-----\n" + PEM_BODY + "\n-----END PUBLIC KEY-----",
    "aws_docs_id": "AKIA" + "IOSFODNN7EXAMPLE",
}


def _run_hook(tmp_path, response, tool="Bash"):
    env = {**os.environ, "HOME": str(tmp_path), "SAMURAI_ROOT": str(tmp_path / "root")}
    started = time.monotonic()
    proc = subprocess.run(
        [sys.executable, str(ROOT / "bin" / "secret_scrubber_realtime.py")],
        input=json.dumps({"hook_event_name": "PostToolUse", "tool_name": tool,
                          "tool_input": {"command": "x"}, "tool_response": response}),
        capture_output=True, text=True, env=env, timeout=30)
    log = tmp_path / ".claude" / "data" / "secret_scrubber_realtime.jsonl"
    rows = [json.loads(r) for r in log.read_text().splitlines()] if log.exists() else []
    return proc, rows, time.monotonic() - started


@pytest.mark.parametrize("name", LEAKS)
def test_hook_logs_the_leak_without_the_value(tmp_path, name):
    secret = LEAKS[name]
    proc, rows, _ = _run_hook(tmp_path, {"stdout": f"before\n{secret}\nafter", "stderr": ""})
    assert proc.returncode == 0
    assert len(rows) == 1 and rows[0]["findings_count"] >= 1, (name, proc.stderr)
    assert BODY not in json.dumps(rows) + proc.stderr


@pytest.mark.parametrize("name", LEAKS)
def test_static_scan_finds_the_leak(name):
    assert scan_text(LEAKS[name], "t"), name


@pytest.mark.parametrize("name", HARMLESS)
def test_harmless_text_is_not_reported(tmp_path, name):
    _, rows, _ = _run_hook(tmp_path, {"stdout": HARMLESS[name], "stderr": ""})
    assert rows == []
    assert scan_text(HARMLESS[name], "t") == []


def test_read_output_nested_in_the_response_is_scanned(tmp_path):
    _, rows, _ = _run_hook(
        tmp_path, {"type": "text", "file": {"content": LEAKS["aws_access_key"]}}, tool="Read")
    assert rows and rows[0]["labels"] == ["aws_access_key"]


def test_redaction_removes_the_whole_private_key():
    import re
    text = "a\n" + _pem("RSA") + "\nb"
    for pattern, _name in SECRET_PATTERNS:
        text = re.sub(pattern, "X", text)
    assert BODY not in text and text.startswith("a\n") and text.endswith("\nb")


@pytest.mark.parametrize("filler", [
    "-----BEGIN RSA PRIVATE KEY-----\n", "sk-", "ghp_", "aws_secret_access_key=", "A" * 64 + "\n"])
def test_large_hostile_output_stays_fast(tmp_path, filler):
    text = filler * (1_000_000 // len(filler))
    _, _, seconds = _run_hook(tmp_path, {"stdout": text, "stderr": ""})
    assert seconds < 5
