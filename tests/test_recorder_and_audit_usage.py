"""Acceptance tests: `samurai audit` and the session recorder.

S2. Both report the same tokens and cost for the same transcript.
S3. `turns` counts user prompts; session end refreshes the dashboard payload without adding a
    history row, keeps its "version" key, and leaves a git checkout's payload alone.

Both run as real processes on a copy of the product with a throwaway HOME.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = "dashboard-ui/public/wid_payload.json"


class Install:
    def __init__(self, tmp: Path):
        self.tmp, self.root, self.home = tmp, tmp / "my package", tmp / "home"
        (self.home / ".claude").mkdir(parents=True)
        listed = subprocess.run(["git", "ls-files", "-z", "-co", "--exclude-standard"], cwd=ROOT,
                                capture_output=True, text=True, check=True, timeout=60).stdout
        for name in filter(None, listed.split("\0")):
            if name.startswith(("tests/", "dist/", "docs/", "state/daemon.pid")) or name == PAYLOAD:
                continue
            if (ROOT / name).is_file():
                (self.root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / name, self.root / name)
        self.env = {
            "HOME": str(self.home), "SAMURAI_HOME": str(self.home / ".samurai"), "TMPDIR": str(tmp),
            "PATH": "/usr/bin:/bin", "SAMURAI_ROOT": str(self.root),
            "ORDER_SAMURAI_ROOT": str(self.root), "AGENTICA_REPO_ROOT": str(tmp / "no-repo"),
            "AGENTICA_PROJECTS_ROOT": str(tmp / "no-projects"), "CODEX_HOME": str(tmp / "codex-home"),
            "SAMURAI_CODEX_APP_BIN": str(tmp / "no-app/codex"),
            "SAMURAI_APPLICATIONS_DIR": str(tmp / "no-apps"), "SAMURAI_NO_UPDATE_CHECK": "1",
            "GIT_CEILING_DIRECTORIES": str(tmp), "PYTHONDONTWRITEBYTECODE": "1",
            "PIG_LMSTUDIO_URL": "http://127.0.0.1:9/v1/chat/completions",
        }

    def transcript(self, lines: list[str]) -> Path:
        path = self.tmp / "logs" / "-Users-buyer-project" / "s-1.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        return path

    def _run(self, args: list[str], stdin: str = "") -> subprocess.CompletedProcess:
        """`args` follow the interpreter; a leading -S leaves it without third-party packages."""
        return subprocess.run([sys.executable, *args], cwd=self.tmp, env=self.env, input=stdin,
                              capture_output=True, text=True, timeout=60)

    def record(self, lines: list[str], flags: tuple[str, ...] = ()) -> dict:
        """Run the SessionEnd hook on a transcript and return the one record it adds."""
        log = self.home / ".claude/telemetry/telemetry.jsonl"
        before = log.read_text().splitlines() if log.exists() else []
        done = self._run([*flags, str(self.root / "bin/agentica_emit.py")], json.dumps({
            "hook_event_name": "SessionEnd", "session_id": "s-1", "cwd": str(self.tmp / "project"),
            "transcript_path": str(self.transcript(lines))}))
        assert done.returncode == 0, done.stdout + done.stderr
        added = (log.read_text().splitlines() if log.exists() else [])[len(before):]
        assert len(added) == 1, f"records added: {len(added)}\n{done.stdout}{done.stderr}"
        return json.loads(added[0])

    def audit(self, lines: list[str]) -> dict:
        self.transcript(lines)
        done = self._run([str(self.root / "bin/first_blood.py"), "--json", "--logs-dir",
                          str(self.tmp / "logs"), "--codex-dir", str(self.tmp / "no-codex")])
        assert done.returncode == 0, done.stdout + done.stderr
        return json.loads(done.stdout)


@pytest.fixture
def install(tmp_path):
    return Install(tmp_path)


def _line(kind: str, content, *, meta: bool = False, **message) -> str:
    row = {"type": kind, "timestamp": "2026-01-01T00:00:00Z",
           "message": {"role": kind, "content": content, **message}}
    if meta:
        row["isMeta"] = True
    return json.dumps(row, ensure_ascii=False)


def _reply(message_id: str, model: str = "claude-opus-5", text: str = "ok", **usage) -> str:
    usage = {"input_tokens": 1_000, "output_tokens": 200, "cache_read_input_tokens": 5_000, **usage}
    return _line("assistant", [{"type": "text", "text": text}], id=message_id, model=model, usage=usage)


SPLIT_WRITES = {"cache_creation_input_tokens": 3_000,
                "cache_creation": {"ephemeral_5m_input_tokens": 1_000, "ephemeral_1h_input_tokens": 2_000}}
TRANSCRIPTS = {
    "blocks-repeating-one-id": [_reply("a", output_tokens=1, **SPLIT_WRITES), _reply("a", **SPLIT_WRITES)],
    "two-models": [_reply("a"), _reply("b", "claude-haiku-4-5-20251001")],
    "another-vendor": [_reply("a", "gpt-6-astra")],
    "synthetic-line": [_reply("a"), _reply("b", "<synthetic>", input_tokens=0, output_tokens=0,
                                           cache_read_input_tokens=0)],
    "unicode-line-separator-in-text": [_reply("a", text="one\u2028two")],
    "broken-and-non-object-lines": ["not json", "[1]", "7", "null", _reply("a")],
}


@pytest.mark.parametrize("name", TRANSCRIPTS)
def test_s2_audit_and_recorder_report_the_same_tokens_and_cost(install, name):
    lines = TRANSCRIPTS[name]
    report = install.audit(lines)
    stats = report["harnesses"]["claude"]
    record = install.record(lines)
    audit = (stats["tokens_input"], stats["tokens_output"], stats["tokens_cached"], report["total_cost"])
    recorder = (record["tokens_prompt"], record["tokens_completion"], record.get("cache_read_tokens") or 0,
                record.get("total_cost"))
    assert audit[:3] == recorder[:3], f"tokens: audit {audit} recorder {recorder}"
    # A telemetry record must hold a number, so the recorder stores an unknown cost as 0.
    assert recorder[3] == (0 if audit[3] is None else pytest.approx(audit[3], abs=5.1e-5)), \
        f"cost: audit {audit} recorder {recorder}"


def test_s2_guard_the_figures_are_the_real_ones(install):
    record = install.record(TRANSCRIPTS["blocks-repeating-one-id"])
    assert (record["tokens_prompt"], record["tokens_completion"], record["cache_read_tokens"]) == (1_000, 200, 5_000)
    expected = (1_000 * 5 + 200 * 25 + 5_000 * 0.50 + 1_000 * 5 * 1.25 + 2_000 * 5 * 2) / 1_000_000
    assert record["total_cost"] == pytest.approx(expected, abs=1e-6)


# ── S3. turns ────────────────────────────────────────────────────────────────

TOOL_RESULT = [{"type": "tool_result", "tool_use_id": "t", "content": "done"}]


def test_s3_turns_counts_prompts_not_tool_results_or_meta_lines(install):
    record = install.record([
        _line("user", "first prompt"), _reply("a"),
        _line("user", TOOL_RESULT), _reply("b"),
        _line("user", "Caveat: added by the program", meta=True),
        _line("user", [{"type": "text", "text": "added by the program"}], meta=True),
        _line("user", [{"type": "text", "text": "second prompt"}]), _reply("c"),
    ])
    assert record["turns"] == 2


def test_s3_a_prompt_that_is_only_a_picture_is_a_turn(install):
    picture = [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AAAA"}}]
    record = install.record([_line("user", picture), _reply("a")])
    assert record["turns"] == 1


# ── S3. dashboard payload ────────────────────────────────────────────────────

SESSION = [_line("user", "prompt"), _reply("a")]
OLD = {"version": {"current_version": "2.5.1", "latest_version": "9.9.9", "update_available": True},
       "stale-marker": True}


def _seed(install: Install) -> tuple[Path, Path]:
    payload = install.root / PAYLOAD
    payload.parent.mkdir(parents=True, exist_ok=True)
    payload.write_text(json.dumps(OLD))
    history = install.tmp / "Data/telemetry/metrics_history.jsonl"
    history.parent.mkdir(parents=True)
    history.write_text('{"week": "2026-W01"}\n')
    return payload, history


def test_s3_session_end_refreshes_the_payload_and_keeps_its_version(install):
    payload, _ = _seed(install)
    install.record(SESSION)
    after = json.loads(payload.read_text())
    assert "stale-marker" not in after and "pillars" in after, "the payload was not rebuilt"
    assert after["version"] == OLD["version"]
    assert after["record_counts"], "no counts in the rebuilt payload"


def test_s3_session_end_adds_no_history_row(install):
    payload, history = _seed(install)
    before = {p: p.read_bytes() for p in install.tmp.rglob("*history*.jsonl")}
    install.record(SESSION)
    install.record(SESSION)
    after = {p: p.read_bytes() for p in install.tmp.rglob("*history*.jsonl")}
    assert history in after and after == before
    assert "pillars" in json.loads(payload.read_text()), "the payload was not rebuilt"


@pytest.mark.parametrize("git", ["directory", "file"])
def test_s3_payload_of_a_git_checkout_is_left_alone(install, git):
    payload, _ = _seed(install)
    if git == "directory":
        (install.root / ".git").mkdir()
    else:
        (install.root / ".git").write_text("gitdir: /nonexistent\n")
    before = payload.read_bytes()
    install.record(SESSION)
    assert payload.read_bytes() == before


# ── T4 ───────────────────────────────────────────────────────────────────────

def test_t4_record_has_no_rule_violations(install):
    log = install.home / ".claude/data/principle_violations.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text('{"ts": "2026-01-01T00:00:00Z", "rule": "x"}\n')
    assert "rule_violations" not in install.record(SESSION)


def test_t4_refresh_keeps_the_stuck_remediations(install):
    payload, _ = _seed(install)
    stuck = [{"skill": "/demo", "metric": "arts:Test", "runs": 4}]
    payload.write_text(json.dumps({**OLD, "remediation_efficacy": {"stuck_remediations": stuck}}))
    install.record(SESSION)
    after = json.loads(payload.read_text())
    assert "stale-marker" not in after, "the payload was not rebuilt"
    assert after["remediation_efficacy"]["stuck_remediations"] == stuck


def _venv(install: Install, samurai_home: Path) -> Path:
    """A stand-in for the report venv: the test's Python, which has jsonschema. Notes each use."""
    python = samurai_home / "venv/bin/python"
    used = install.tmp / "venv-used"
    python.parent.mkdir(parents=True)
    python.write_text(f'#!/bin/sh\necho used >> "{used}"\nexec "{sys.executable}" "$@"\n')
    python.chmod(0o755)
    return used


def test_t4_guard_without_site_packages_jsonschema_cannot_be_imported(install):
    assert install._run(["-S", "-c", "import jsonschema"]).returncode != 0


@pytest.mark.parametrize("where", ["SAMURAI_HOME", "default-home"])
def test_t4_the_report_venv_does_the_refresh_when_jsonschema_is_missing(install, where):
    if where == "SAMURAI_HOME":
        install.env["SAMURAI_HOME"] = str(install.tmp / "elsewhere")
        used = _venv(install, install.tmp / "elsewhere")
    else:
        del install.env["SAMURAI_HOME"]
        used = _venv(install, install.home / ".samurai")
    payload, _ = _seed(install)
    install.record(SESSION, flags=("-S",))
    assert used.exists(), "the venv Python was not run"
    after = json.loads(payload.read_text())
    assert "stale-marker" not in after and "pillars" in after, "the payload was not rebuilt"


def test_t4_without_jsonschema_or_a_venv_the_record_is_still_written(install):
    payload, _ = _seed(install)
    before = payload.read_bytes()
    record = install.record(SESSION, flags=("-S",))  # record() also asserts exit 0
    assert record["tokens_prompt"] == 1_000
    assert payload.read_bytes() == before


# ── T5. the audit total ──────────────────────────────────────────────────────

def test_t5_a_message_copied_into_a_second_transcript_counts_once(install):
    path = install.transcript([_reply("shared")])
    (path.parent / "s-2.jsonl").write_text(_reply("shared") + "\n" + _reply("own") + "\n", encoding="utf-8")
    report = install.audit([_reply("shared")])
    stats = report["harnesses"]["claude"]
    assert (stats["tokens_input"], stats["tokens_output"], stats["tokens_cached"]) == (2_000, 400, 10_000)
    assert report["total_cost"] == pytest.approx(2 * (1_000 * 5 + 200 * 25 + 5_000 * 0.50) / 1e6, abs=1e-4)


@pytest.mark.parametrize("models, cost", [
    (("claude-opus-5", "gpt-6-astra"), (1_000 * 5 + 200 * 25 + 5_000 * 0.50) / 1e6),
    (("gpt-6-astra",), None),
], ids=["claude-and-another-vendor", "only-another-vendor"])
def test_t5_audit_costs_the_claude_part(install, models, cost):
    report = install.audit([_reply(str(i), model) for i, model in enumerate(models)])
    assert report["total_cost"] == (None if cost is None else pytest.approx(cost, abs=1e-4))
