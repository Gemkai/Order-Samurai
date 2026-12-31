"""The rival as one direct API call (Pro), for people with a single coding tool and a key from another provider.

One provider so far: OpenAI. The call goes from this machine to that provider and is billed to the user's key.
The key comes from the environment or the system keychain. It is sent in one request header, and is never
written, printed, or passed on a command line.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

NAME = "OpenAI"
AUTHOR = "codex"  # the coding tool that runs the same company's models
MODEL = "gpt-6.2-sol"
# Fixed on purpose: OPENAI_BASE_URL is not read, so that nothing in the environment can send the key elsewhere.
API = "https://api.openai.com/v1"
VARIABLE = "OPENAI_API_KEY"
KEYCHAIN = "order-samurai-openai"
PRICE_IN, PRICE_OUT = 2.00, 10.00  # US dollars per million tokens, https://platform.openai.com/docs/pricing
PRICES_CHECKED = "2026-12-30"
MAX_OUTPUT = 16_000  # tokens, thinking included: the ceiling on what one check can cost
MAX_REPLY = 4_000_000  # bytes


def _keychain_command() -> list[str] | None:
    if sys.platform == "darwin":
        return ["/usr/bin/security", "find-generic-password", "-s", KEYCHAIN, "-w"]
    tool = shutil.which("secret-tool")
    return [tool, "lookup", "service", KEYCHAIN] if tool else None


def key() -> tuple[str, str]:
    """(the key, where it was found), or two empty strings."""
    value = os.environ.get(VARIABLE, "").strip()
    if value:
        return value, f"the {VARIABLE} environment variable"
    command = _keychain_command()
    if command:
        try:
            found = subprocess.run(command, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return "", ""
        if found.returncode == 0 and found.stdout.strip():
            return found.stdout.strip(), "the system keychain"
    return "", ""


def how_to_add() -> str:
    lines = [f"No {NAME} API key was found. Make one just for Order Samurai, with a monthly spending limit, at "
             "https://platform.openai.com/api-keys"]
    if sys.platform == "darwin":
        lines += ["Then save it in the keychain. This asks for the key, so it stays out of your shell history:",
                  f'  security add-generic-password -a "$USER" -s {KEYCHAIN} -w']
    elif shutil.which("secret-tool"):
        lines += ["Then save it in the keychain. This asks for the key, so it stays out of your shell history:",
                  f'  secret-tool store --label="Order Samurai" service {KEYCHAIN}']
    lines.append(f"Or set {VARIABLE} in the environment that runs Order Samurai and its dashboard.")
    return "\n".join(lines)


def cost(tokens_in: float, tokens_out: float) -> float:
    return (tokens_in * PRICE_IN + tokens_out * PRICE_OUT) / 1_000_000


def estimate(prompt: str) -> str:
    """The most one check should cost. Three characters per token is on the high side for English and JSON."""
    return (f"It is billed to your {NAME} API key: at most about ${cost(len(prompt) / 3, MAX_OUTPUT):.2f} "
            f"(estimate, {MODEL} list prices of {PRICES_CHECKED}).")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):  # urllib would send the key along to the new address
        return None


def _clean(text: str, secret: str) -> str:
    """Provider messages can quote the key, whole or in part."""
    return re.sub(r"\bsk-\S+", "[key hidden]", text.replace(secret, "[key hidden]"))


def _request(path: str, secret: str, limit: float, body: dict | None = None) -> tuple[int, dict, str]:
    """(HTTP status or 0, the answer, what went wrong). Never raises, and no text it returns holds the key."""
    if not re.fullmatch(r"[!-~]+", secret):
        return 401, {}, f"the {NAME} API key holds a space or another character that no key has"
    try:
        request = urllib.request.Request(
            API + path, data=None if body is None else json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {secret}", "Content-Type": "application/json"})
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=limit) as reply:
            answer = json.loads(reply.read(MAX_REPLY))
        return 200, answer if isinstance(answer, dict) else {}, ""
    except urllib.error.HTTPError as error:
        if error.code == 401:
            return 401, {}, f"{NAME} rejected the API key"
        try:
            detail = str(json.loads(error.read(20_000))["error"]["message"])
        except (OSError, ValueError, KeyError, TypeError):
            detail = "no reason given"
        return error.code, {}, _clean(f"{NAME} answered with error {error.code}: {detail}", secret)
    except TimeoutError:
        return 0, {}, f"{NAME} did not answer in {limit:.0f} seconds"
    except (OSError, ValueError) as error:  # URLError is an OSError
        return 0, {}, _clean(f"{NAME} could not be reached or gave an unreadable answer "
                             f"({getattr(error, 'reason', None) or type(error).__name__})", secret)


def test_key(secret: str) -> tuple[bool, str]:
    """(whether the key may be used, a warning or the reason it may not). Looking up the model costs nothing."""
    status, _, problem = _request(f"/models/{MODEL}", secret, 20)
    return status not in (401, 404), problem


def ask(prompt: str, limit: float) -> tuple[int, str, str]:
    """(exit code, answer, error text), like run_agent.run_tool. The model gets this text and no tools."""
    secret, _ = key()
    if not secret:
        return 1, "", f"no {NAME} API key was found"
    status, answer, problem = _request("/responses", secret, limit, {
        "model": MODEL, "input": prompt, "store": False, "max_output_tokens": MAX_OUTPUT,
        "reasoning": {"effort": "medium"}})
    if status != 200:
        return 1, "", problem
    try:
        text = "".join(part["text"] for item in answer["output"] if item["type"] == "message"
                       for part in item["content"] if part["type"] == "output_text")
    except (KeyError, TypeError):
        text = ""
    if answer.get("status") != "completed" or not text.strip():
        details = answer.get("incomplete_details")
        why = details.get("reason") if isinstance(details, dict) else None
        return 1, "", _clean(f"{NAME} did not finish its answer ({why or answer.get('status') or 'no text'})", secret)
    used = answer.get("usage")
    used = used if isinstance(used, dict) else {}
    tokens = used.get("input_tokens"), used.get("output_tokens")
    if all(type(n) is int for n in tokens):
        print(f"{NAME} used {tokens[0]:,} input and {tokens[1]:,} output tokens, about ${cost(*tokens):.3f}.", flush=True)
    return 0, _clean(text, secret).strip(), ""
