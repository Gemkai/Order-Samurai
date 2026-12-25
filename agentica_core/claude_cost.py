"""Tokens and estimated cost of a Claude Code session, from its transcript lines.

Shared by `samurai audit` (bin/first_blood.py) and the session recorder
(bin/agentica_emit.py). An estimate at list price, never an invoice.
"""
from __future__ import annotations

import re

# USD per million tokens (input, output, cache read), from
# https://platform.claude.com/docs/en/about-claude/pricing on 2026-12-25. Per family, newest
# first: the first version that is not newer than the model's own applies.
PRICES: dict[str, list[tuple[tuple[int, int], tuple[float, float, float]]]] = {
    "opus": [((5, 5), (4.0, 20.0, 0.20)), ((4, 5), (5.0, 25.0, 0.50)), ((0, 0), (15.0, 75.0, 1.50))],
    "sonnet": [((5, 5), (2.0, 10.0, 0.10)), ((5, 0), (2.0, 10.0, 0.20)), ((0, 0), (3.0, 15.0, 0.30))],
    "haiku": [((5, 5), (0.10, 0.50, 0.01)), ((4, 5), (1.0, 5.0, 0.10)), ((0, 0), (0.80, 4.0, 0.08))],
    "fable": [((5, 2), (8.0, 40.0, 0.20)), ((5, 1), (10.0, 50.0, 0.25)), ((0, 0), (10.0, 50.0, 1.0))],
}
PRICES["mythos"] = PRICES["fable"]
# Haiku 5.5 charges more for a request whose prompt is over 100,000 tokens.
HAIKU_LONG_PROMPT = (0.50, 2.50, 0.05)
CACHE_WRITE_5M, CACHE_WRITE_1H = 1.25, 2.0  # times the input price

_OTHER_VENDOR = re.compile(r"^(?:openai/|google/|gpt-|codex(?:-|$)|o\d(?:-|$)|chatgpt-|gemini|gemma|llama|"
                           r"meta-llama/|mistral|mixtral|qwen|deepseek|grok|x-ai/|command-r)")
# claude-opus-5-5, claude-haiku-4-5-20251001 and the older claude-3-5-sonnet-20241022
_FAMILY = "|".join(PRICES)
_VERSION = re.compile(rf"(?:{_FAMILY})-(\d{{1,2}})(?!\d)(?:-(\d{{1,2}})(?!\d))?|"
                      rf"(\d{{1,2}})(?:-(\d{{1,2}}))?-(?:{_FAMILY})")


def price_for(model: str, prompt_tokens: int = 0) -> tuple[float, float, float] | None:
    """List price of a model, or None for another vendor's. A name without a version gets
    its family's newest price, an unknown name Sonnet's."""
    name = re.sub(r"(?<=\d)\.(?=\d)", "-", (model or "").lower())  # claude-opus-4.5, a router's spelling
    if _OTHER_VENDOR.match(name):
        return None
    family = next((f for f in PRICES if f in name), None)
    tiers = PRICES[family or "sonnet"]
    found = _VERSION.search(name)
    if family is None or found is None:
        version, price = tiers[0]
    else:
        own = (int(found[1] or found[3]), int(found[2] or found[4] or 0))
        version, price = next(tier for tier in tiers if own >= tier[0])
    if family == "haiku" and version == (5, 5) and prompt_tokens > 100_000:
        return HAIKU_LONG_PROMPT
    return price


def _count(usage: dict, key: str) -> int:
    value = usage.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def request_cost(model: str, usage: dict) -> float | None:
    """Estimated USD of one request, or None when its model has no known price."""
    tokens_in, tokens_out = _count(usage, "input_tokens"), _count(usage, "output_tokens")
    read = _count(usage, "cache_read_input_tokens")
    split = usage.get("cache_creation")
    split = split if isinstance(split, dict) else {}
    hour = _count(split, "ephemeral_1h_input_tokens")
    # Without the split, count a write as the cheaper 5-minute kind.
    five = max(_count(usage, "cache_creation_input_tokens") - hour, _count(split, "ephemeral_5m_input_tokens"))
    if not (tokens_in or tokens_out or read or hour or five):
        return 0.0
    price = price_for(model, tokens_in + read + hour + five)
    if price is None:
        return None
    p_in, p_out, p_read = price
    return (tokens_in * p_in + tokens_out * p_out + read * p_read
            + (five * CACHE_WRITE_5M + hour * CACHE_WRITE_1H) * p_in) / 1_000_000


class SessionUsage:
    """Add each transcript message once read. Claude Code writes one line per content block and
    repeats the request's usage on each, so only the last line of a message id counts. `seen`,
    shared by a scan of many transcripts, skips history that a later session copied."""

    def __init__(self, seen: dict | None = None) -> None:
        self._seen = {} if seen is None else seen
        self._requests: dict[object, tuple[str, dict]] = {}

    def add(self, message: dict) -> None:
        usage = message.get("usage")
        if isinstance(usage, dict) and usage:
            key = message.get("id") or object()
            if self._seen.setdefault(key, self) is not self:
                return
            self._requests[key] = (str(message.get("model") or ""), usage)

    def total(self, key: str) -> int:
        return sum(_count(usage, key) for _model, usage in self._requests.values())

    def cost(self) -> float | None:
        """The requests with a known price; None when there are requests and none has one."""
        costs = [request_cost(model, usage) for model, usage in self._requests.values()]
        known = [c for c in costs if c is not None]
        return None if costs and not known else round(sum(known), 6)
