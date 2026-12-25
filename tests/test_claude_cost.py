"""Acceptance tests for agentica_core/claude_cost.py: tokens and estimated cost of a session.

Prices are list prices in USD per million tokens (input, output, cache read). Cache writes
cost 1.25x the input price for 5 minutes and 2x for 1 hour.
"""
from __future__ import annotations

import pytest

from agentica_core.claude_cost import SessionUsage, request_cost

PRICES = [
    ("claude-opus-5-5", 4, 20, 0.20), ("claude-opus-5-6", 4, 20, 0.20),
    ("claude-opus-5", 5, 25, 0.50), ("claude-opus-4-8", 5, 25, 0.50),
    ("claude-opus-4-5", 5, 25, 0.50), ("claude-opus-4-5-20251101", 5, 25, 0.50),
    ("claude-opus-4-1", 15, 75, 1.50), ("claude-opus-4-1-20250805", 15, 75, 1.50),
    ("claude-opus-4-20250514", 15, 75, 1.50),
    ("claude-sonnet-5-5", 2, 10, 0.10), ("claude-sonnet-5", 2, 10, 0.20),
    ("claude-sonnet-4-6", 3, 15, 0.30),
    ("claude-haiku-5-5", 0.10, 0.50, 0.01), ("claude-haiku-4-5-20251001", 1, 5, 0.10),
    ("claude-fable-5-2", 8, 40, 0.20), ("claude-fable-5-1", 10, 50, 0.25),
    ("claude-3-5-sonnet-20241022", 3, 15, 0.30),
]
N = 10_000  # small enough that Haiku 5.5 stays on its short-prompt price


def _usage(tokens_in=0, tokens_out=0, read=0, five=0, hour=0) -> dict:
    """A usage block shaped as Claude Code writes it."""
    return {"input_tokens": tokens_in, "output_tokens": tokens_out, "cache_read_input_tokens": read,
            "cache_creation_input_tokens": five + hour,
            "cache_creation": {"ephemeral_5m_input_tokens": five, "ephemeral_1h_input_tokens": hour}}


def _message(model: str, usage: dict, message_id: str | None = None) -> dict:
    message = {"role": "assistant", "model": model, "usage": usage}
    if message_id:
        message["id"] = message_id
    return message


def _session(*messages: dict) -> SessionUsage:
    session = SessionUsage()
    for message in messages:
        session.add(message)
    return session


@pytest.mark.parametrize("model, p_in, p_out, p_read", PRICES, ids=[p[0] for p in PRICES])
def test_s1_each_model_is_charged_its_list_price(model, p_in, p_out, p_read):
    expected = {
        "input": N * p_in, "output": N * p_out, "cache-read": N * p_read,
        "write-5m": N * p_in * 1.25, "write-1h": N * p_in * 2,
    }
    usages = {"input": _usage(tokens_in=N), "output": _usage(tokens_out=N), "cache-read": _usage(read=N),
              "write-5m": _usage(five=N), "write-1h": _usage(hour=N)}
    got = {kind: request_cost(model, usage) for kind, usage in usages.items()}
    assert got == pytest.approx({kind: value / 1_000_000 for kind, value in expected.items()})


def test_s1_mixed_cache_writes_are_each_charged_their_own_rate():
    got = request_cost("claude-opus-5", _usage(five=1_000_000, hour=1_000_000))
    assert got == pytest.approx(5 * 1.25 + 5 * 2)


def test_s1_cache_write_without_a_split_is_charged_as_five_minutes():
    got = request_cost("claude-opus-5", {"cache_creation_input_tokens": 1_000_000})
    assert got == pytest.approx(5 * 1.25)


@pytest.mark.parametrize("kind", ["tokens_in", "read", "five", "hour"])
@pytest.mark.parametrize("prompt, long_prompt", [(100_000, False), (100_001, True)],
                         ids=["at-100k", "over-100k"])
def test_s1_haiku_55_long_prompt_price_counts_the_whole_prompt(kind, prompt, long_prompt):
    parts = {"tokens_in": 1_000, kind: 1_000}
    parts[kind] = prompt - (1_000 if kind != "tokens_in" else 0)
    p_in, p_out, p_read = (0.50, 2.50, 0.05) if long_prompt else (0.10, 0.50, 0.01)
    expected = (parts.get("tokens_in", 0) * p_in + 500 * p_out + parts.get("read", 0) * p_read
                + parts.get("five", 0) * p_in * 1.25 + parts.get("hour", 0) * p_in * 2) / 1_000_000
    assert request_cost("claude-haiku-5-5", _usage(tokens_out=500, **parts)) == pytest.approx(expected)


def test_s1_output_does_not_count_toward_the_haiku_prompt_size():
    got = request_cost("claude-haiku-5-5", _usage(tokens_in=1_000, tokens_out=200_000))
    assert got == pytest.approx((1_000 * 0.10 + 200_000 * 0.50) / 1_000_000)


def test_s1_haiku_long_prompt_price_applies_per_request_not_per_session():
    short = _usage(tokens_in=60_000)
    session = _session(_message("claude-haiku-5-5", short, "a"), _message("claude-haiku-5-5", short, "b"))
    assert session.cost() == pytest.approx(120_000 * 0.10 / 1_000_000)


def test_s1_a_repeated_message_id_counts_once_using_the_last_line():
    session = _session(*[_message("claude-opus-5", _usage(100, out, 10), "msg_1") for out in (1, 40, 90)])
    assert (session.total("input_tokens"), session.total("output_tokens"),
            session.total("cache_read_input_tokens")) == (100, 90, 10)
    assert session.cost() == pytest.approx((100 * 5 + 90 * 25 + 10 * 0.50) / 1_000_000)


def test_s1_lines_without_an_id_each_count():
    line = _message("claude-opus-5", _usage(100, 10))
    session = _session(line, dict(line), dict(line))
    assert (session.total("input_tokens"), session.total("output_tokens")) == (300, 30)
    assert session.cost() == pytest.approx(3 * (100 * 5 + 10 * 25) / 1_000_000)


def test_s1_each_request_is_priced_by_its_own_model():
    session = _session(_message("claude-opus-5", _usage(1_000_000), "a"),
                       _message("claude-haiku-4-5-20251001", _usage(1_000_000), "b"))
    assert session.cost() == pytest.approx(5 + 1)


@pytest.mark.parametrize("model", ["gpt-6-astra", "gemini-3", "openai/gpt-6-sol", "codex-mini-latest"])
def test_s1_another_vendors_model_gives_no_cost(model):
    assert _session(_message(model, _usage(100, 10), "a")).cost() is None


def test_t5_a_session_mixing_vendors_costs_the_claude_part():
    mixed = _session(_message("claude-opus-5", _usage(100, 10), "a"), _message("gpt-6-astra", _usage(100, 10), "b"))
    assert mixed.cost() == pytest.approx((100 * 5 + 10 * 25) / 1_000_000)


@pytest.mark.parametrize("name, price", [
    ("anthropic/claude-opus-4.5", (5, 25, 0.50)), ("claude-3.5-sonnet", (3, 15, 0.30)),
    ("us.anthropic.claude-opus-4-5-20251101-v1:0", (5, 25, 0.50)), ("claude-opus-4-5@20251101", (5, 25, 0.50)),
    ("anthropic.claude-3-5-sonnet-20241022-v2:0", (3, 15, 0.30)),
    ("eu.anthropic.claude-opus-4-1-20250805-v1:0", (15, 75, 1.50)),
    ("anthropic.claude-opus-4-20250514-v1:0", (15, 75, 1.50)), ("claude-haiku-4-5@20251001", (1, 5, 0.10)),
    ("claude-sonnet-4-6[1m]", (3, 15, 0.30)), ("claude-opus-5-5[1m]", (4, 20, 0.20)),
    ("claude-opus-4-8[1m]", (5, 25, 0.50)),
])
def test_t5_other_spellings_of_a_model_name_are_priced_the_same(name, price):
    got = request_cost(name, _usage(tokens_in=10_000, tokens_out=10_000, read=10_000))
    assert got == pytest.approx(sum(price) * 10_000 / 1_000_000)


def test_s1_a_synthetic_zero_usage_line_adds_nothing():
    real = _message("claude-opus-5", _usage(100, 10), "a")
    session = _session(real, _message("<synthetic>", _usage(), "b"))
    assert session.cost() == pytest.approx((100 * 5 + 10 * 25) / 1_000_000)
    assert (session.total("input_tokens"), session.total("output_tokens")) == (100, 10)
