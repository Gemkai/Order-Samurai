"""Estimated cost of a Codex session at OpenAI's API list prices.

Codex logs record tokens and the model, never a price, and most Codex use is covered by a
ChatGPT plan with no bill per token. So this is what the same tokens would cost through the
API, not what anyone was charged. A model that is not listed here stays unpriced.
"""
from __future__ import annotations

# When OpenAI's pages below were read. https://developers.openai.com/api/docs/pricing and
# https://developers.openai.com/api/docs/models/<model>
PRICES_CHECKED = "Dec 14-28, 2026"
# Standard tier, USD per million tokens: (input, cached input, output).
PRICES: dict[str, tuple[float, float, float]] = {
    "gpt-6.3-astra": (8.0, 0.40, 40.0),
    "gpt-6.2-astra": (8.0, 0.40, 40.0),
    "gpt-6-astra": (10.0, 1.0, 50.0),
    "gpt-6.2-sol": (2.0, 0.10, 10.0),
    "gpt-6.1-sol": (2.0, 0.10, 10.0),
    "gpt-6-sol": (2.0, 0.20, 10.0),
    "gpt-6.1-terra": (1.0, 0.05, 5.0),
    "gpt-6-luna": (0.10, 0.01, 0.50),
    "gpt-5.6-sol": (5.0, 0.50, 30.0),
    "gpt-5.6-terra": (2.0, 0.20, 12.0),
    "gpt-5.6-luna": (0.20, 0.02, 1.20),
    "gpt-5.5": (5.0, 0.50, 30.0),
    "gpt-5.4": (2.5, 0.25, 15.0),
    "gpt-5.4-mini": (0.75, 0.075, 4.5),
    "gpt-5.3-codex": (1.75, 0.175, 14.0),
}
# A request with more input than this costs twice the input and 1.5 times the output price.
LONG_PROMPT_TOKENS = 272_000
NO_LONG_PROMPT_RATE = frozenset({"gpt-5.4-mini", "gpt-5.3-codex"})
CACHE_WRITE = 1.25  # times the input price
_FIELDS = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens")


def _counts(usage) -> tuple[int, ...] | None:
    if not isinstance(usage, dict):
        return None
    values = tuple(usage.get(key) or 0 for key in _FIELDS)
    return values if all(type(v) is int and v >= 0 for v in values) else None


def request_cost(model: str | None, counts: tuple[int, ...], prompt_tokens: int) -> float | None:
    """USD for these (input, cached, cache write, output) tokens; None when it can't be known.
    Input includes the cached and cache-write tokens."""
    price = PRICES.get(model or "")
    tokens_in, cached, written, tokens_out = counts
    plain = tokens_in - cached - written
    if price is None or plain < 0:
        return None
    p_in, p_cached, p_out = price
    long = prompt_tokens > LONG_PROMPT_TOKENS and model not in NO_LONG_PROMPT_RATE
    cost_in = plain * p_in + cached * p_cached + written * p_in * CACHE_WRITE
    return (cost_in * (2 if long else 1) + tokens_out * p_out * (1.5 if long else 1)) / 1_000_000


class SessionCost:
    """Add each token_count event with the model in use at that point. Totals in the log are
    cumulative and a snapshot can repeat, so each event is priced by what it added."""

    def __init__(self) -> None:
        self._previous = (0, 0, 0, 0)
        self._cost: float | None = None
        self._unknown = False

    def add(self, model: str | None, info: dict) -> None:
        total = _counts(info.get("total_token_usage"))
        if total is None:
            return
        added = tuple(new - old for new, old in zip(total, self._previous))
        last = _counts(info.get("last_token_usage"))
        if min(added) < 0:  # the count started again
            added = last or total
        self._previous = total
        if not any(added):
            return
        cost = request_cost(model, added, (last or added)[0])
        if cost is None:
            self._unknown = True
        else:
            self._cost = (self._cost or 0.0) + cost

    def cost(self) -> float | None:
        """None when nothing was recorded or any part of the session has no known price."""
        return None if self._unknown else self._cost
