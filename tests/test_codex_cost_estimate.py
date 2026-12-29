"""Codex dollars: an estimate at OpenAI's list prices, never invented for an unknown model."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _usage(tokens_in, cached, out, written=0):
    return {"input_tokens": tokens_in, "cached_input_tokens": cached,
            "cache_write_input_tokens": written, "output_tokens": out}


def _session(folder, name, *steps):
    """steps: a model name, or (total usage, last usage)."""
    rows = [{"type": "session_meta", "payload": {"id": name, "cwd": "/w/p"}}]
    for step in steps:
        if isinstance(step, str):
            rows.append({"type": "turn_context", "payload": {"model": step}})
        else:
            rows.append({"type": "event_msg", "payload": {"type": "token_count", "info": {
                "total_token_usage": step[0], "last_token_usage": step[1]}}})
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"rollout-{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def _report(tmp_path, *flags):
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "CODEX_HOME": str(tmp_path / ".codex")}
    r = subprocess.run([sys.executable, str(ROOT / "bin/first_blood.py"), *flags], env=env,
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout) if "--json" in flags else r.stdout


@pytest.fixture
def sessions(tmp_path):
    return tmp_path / ".codex" / "sessions" / "2026"


def _cost(tmp_path):
    return _report(tmp_path, "--json")["harnesses"]["codex"]


def test_each_part_is_priced_and_a_repeated_snapshot_counts_once(tmp_path, sessions):
    one = _usage(100_000, 40_000, 10_000)
    two = _usage(250_000, 140_000, 20_000)
    _session(sessions, "a", "gpt-6.2-sol", (one, one), (one, one), (two, _usage(150_000, 100_000, 10_000)))
    # 110k plain x $2 + 140k cached x $0.10 + 20k out x $10, per million
    assert _cost(tmp_path)["total_cost"] == pytest.approx(0.22 + 0.014 + 0.2)


def test_a_model_switch_prices_each_part_with_its_own_model(tmp_path, sessions):
    one, two = _usage(100_000, 0, 0), _usage(200_000, 0, 0)
    _session(sessions, "a", "gpt-6.2-sol", (one, one), "gpt-6.3-astra", (two, one))
    assert _cost(tmp_path)["total_cost"] == pytest.approx(0.2 + 0.8)


def test_a_long_prompt_costs_the_long_prompt_rate(tmp_path, sessions):
    big = _usage(300_000, 0, 10_000)
    _session(sessions, "a", "gpt-6.2-sol", (big, big))
    assert _cost(tmp_path)["total_cost"] == pytest.approx(1.2 + 0.15)


def test_cache_writes_cost_a_quarter_more_than_input(tmp_path, sessions):
    use = _usage(100_000, 0, 0, written=100_000)
    _session(sessions, "a", "gpt-6.2-sol", (use, use))
    assert _cost(tmp_path)["total_cost"] == pytest.approx(0.25)


def test_an_unknown_model_is_left_out_and_said_so(tmp_path, sessions):
    use = _usage(1_000_000, 0, 0)
    _session(sessions, "a", "gpt-6.2-sol", (_usage(100_000, 0, 0),) * 2)
    _session(sessions, "b", "some-local-model", (use, use))
    _session(sessions, "c", "gpt-6.2-sol", (use, use), "some-local-model", (_usage(2_000_000, 0, 0), use))
    stats = _cost(tmp_path)
    assert (stats["total_cost"], stats["priced_sessions"], stats["sessions_scanned"]) == (pytest.approx(0.2), 1, 3)
    text = _report(tmp_path)
    assert "1 of 3 sessions" in text and "not a bill" in text


def test_nothing_priced_prints_no_dollar_figure(tmp_path, sessions):
    use = _usage(1_000, 0, 0)
    _session(sessions, "a", "some-local-model", (use, use))
    text = _report(tmp_path)
    assert "$" not in text and "unavailable" in text


def test_codex_dollars_stay_out_of_the_claude_total(tmp_path, sessions):
    use = _usage(1_000_000, 0, 1_000_000)
    _session(sessions, "a", "gpt-6-astra", (use, use))
    data = _report(tmp_path, "--json")
    assert data["total_cost"] is None and data["spend_spikes"] == []
    assert data["harnesses"]["codex"]["total_cost"] > 50
