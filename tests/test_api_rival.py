"""The rival as one OpenAI API call (Pro): what it sends, what it costs, and that the key shows up nowhere else.
A local server stands in for OpenAI."""
from __future__ import annotations

import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from test_agent_rival import duel, verdicts  # noqa: F401 -- duel is a fixture
from test_run_agent import ROOT, box  # noqa: F401 -- box is a fixture

import api_rival

KEY = "sk-" + "proj-" + "Zz9Yy8Xx7Ww6Vv5Uu4Tt3Ss2Rr1"


def answer(text, **extra):
    return 200, {"status": "completed", "usage": {"input_tokens": 9000, "output_tokens": 1000},
                 "output": [{"type": "reasoning"}, {"type": "message", "content": [{"type": "output_text", "text": text}]}], **extra}


@pytest.fixture
def openai(duel):  # noqa: F811
    """`duel.run` and `duel.turn`, with the API at a local server that records each request."""
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def reply(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            calls.append({"path": self.path, "key": self.headers.get("Authorization"), "body": json.loads(body or "null")})
            status, content = duel.models if self.path.startswith("/models") else duel.answer
            self.send_response(status)
            if status == 302:
                self.send_header("Location", "/elsewhere")
            self.end_headers()
            self.wfile.write(content if isinstance(content, bytes) else json.dumps(content).encode())

        do_GET = do_POST = reply

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    start = (f"import sys; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'bin')!r}]; import api_rival, run_agent; "
             f"api_rival.API = 'http://127.0.0.1:{server.server_port}'; api_rival._keychain_command = lambda: None; "
             "sys.exit(run_agent.main(sys.argv[1:]))")
    duel.env = {**duel.env, "OPENAI_API_KEY": KEY, "OPENAI_BASE_URL": "http://127.0.0.1:1", "NO_PROXY": "127.0.0.1"}
    duel.models, duel.answer, duel.calls = (200, {}), answer(verdicts((1, "confirmed"), (2, "refuted"))), calls
    duel.run = lambda *args, **env: subprocess.run([sys.executable, "-c", start, *args], text=True, capture_output=True,
                                                   env={**duel.env, **env}, timeout=60)
    duel.turn = lambda value, **env: duel.run("--rival", value, **env)
    yield duel
    server.shutdown()
    server.server_close()


def nowhere(box, *runs):  # noqa: F811
    """The key is in no output and in no file."""
    for run in runs:
        assert KEY not in run.stdout + run.stderr and KEY[8:] not in run.stdout + run.stderr
    files = [p for p in box.home.rglob("*") if p.is_file()]
    assert files and not [p for p in files if KEY[8:].encode() in p.read_bytes()]


def test_one_tool_and_one_key_check_every_finding(openai):
    on = openai.turn("openai")
    assert on.returncode == 0, on.stderr
    assert "your own API key" in on.stdout and "can't open files" in on.stdout and "unchecked" not in on.stdout
    r = openai.run("--agent", "security")
    assert r.returncode == 0, r.stdout + r.stderr
    for text in (r.stdout, openai.report()):
        assert "OpenAI tried to refute what Claude Code found" in text
        assert "Finding 1: **confirmed**. reason 1" in text and "Finding 2: **refuted**. reason 2" in text
    assert "OpenAI is now trying to refute the findings." in r.stdout.splitlines()  # the dashboard needs it whole
    assert r.stdout.index("at most about $0.") < r.stdout.index("OpenAI used 9,000 input and 1,000 output tokens, about $0.028.")
    look, ask = openai.calls
    assert look["path"] == f"/models/{api_rival.MODEL}" and ask["path"] == "/responses"
    assert look["key"] == ask["key"] == f"Bearer {KEY}"
    sent = ask["body"]
    assert sent["store"] is False and "tools" not in sent and sent["max_output_tokens"] == api_rival.MAX_OUTPUT
    assert "cannot open files" in sent["input"] and "You can read files" not in sent["input"]
    assert "### 2. Second" in sent["input"] and "Secrets_Detected check" in sent["input"]
    nowhere(openai, on, r)


def test_auto_never_spends_the_users_key(openai):
    on = openai.turn("auto")
    assert "samurai agents rival openai" in on.stdout
    openai.run("--agent", "security")
    assert not openai.calls and "No independent check" in openai.report()


def test_free_cannot_use_it(openai):
    free = openai.home / "free"  # no licence in here, only a leftover setting
    free.mkdir()
    (free / "agent-rival").write_text("openai\n")
    home = {"SAMURAI_HOME": str(free), "HOME": str(free)}
    r = openai.run("--agent", "security", **home)
    assert r.returncode == 0 and "Independent check" not in r.stdout
    r = openai.turn("openai", **home)
    assert r.returncode == 2 and "Pro" in r.stderr
    assert not openai.calls


@pytest.mark.parametrize("key, models, why", [
    ("", (200, {}), "No OpenAI API key was found"),
    (KEY, (401, {"error": {"message": f"Incorrect API key provided: {KEY}"}}), "rejected the API key"),
    (KEY, (404, {"error": {"message": f"no access to the model with {KEY}"}}), "no access to the model"),
    (KEY + " x", (200, {}), "holds a space")])
def test_a_missing_or_refused_key_is_said_when_turning_it_on(openai, key, models, why):
    openai.models = models
    r = openai.turn("openai", OPENAI_API_KEY=key)
    assert r.returncode == 2 and why in r.stderr
    assert not (openai.home / ".samurai/agent-rival").exists()
    nowhere(openai, r)


def test_a_key_that_may_not_list_models_is_kept_with_a_warning(openai):
    openai.models = (403, {"error": {"message": "missing scope"}})
    r = openai.turn("openai")
    assert r.returncode == 0 and "could not be tested" in r.stdout and "missing scope" in r.stdout


@pytest.mark.parametrize("reply, why", [
    ((401, {"error": {"message": f"Incorrect API key provided: {KEY[:12]}***{KEY[-4:]}"}}), "rejected the API key"),
    ((429, {"error": {"message": f"quota exceeded for {KEY}"}}), "error 429: quota exceeded for [key hidden]"),
    ((500, b"<html>"), "error 500: no reason given"),
    ((302, b""), "error 302"),
    ((200, b"not json"), "unreadable answer"),
    ((200, {"status": "completed", "output": None}), "did not finish its answer"),
    (answer("half", status="incomplete", incomplete_details={"reason": "max_output_tokens"}), "max_output_tokens"),
    (answer("I agree with all of it."), "no usable verdicts"),
    (answer(verdicts((1, "confirmed")).replace("reason 1", KEY)), "[key hidden]")])
def test_whatever_goes_wrong_the_report_stays_and_the_key_stays_out(openai, reply, why):
    openai.turn("openai")
    openai.answer = reply
    r = openai.run("--agent", "security")
    assert r.returncode == 0 and "### 1. First" in openai.report() and why in openai.report()
    assert not [c for c in openai.calls if c["path"] == "/elsewhere"]  # the key follows no redirect
    nowhere(openai, r)


def test_openai_does_not_check_its_own_companys_tool(openai):
    openai.tool("codex")
    on = openai.turn("openai")
    r = openai.run("--agent", "security", "--tool", "codex")
    assert on.returncode == 0 and "same company" in r.stdout
    assert [c["path"] for c in openai.calls] == [f"/models/{api_rival.MODEL}"]


def test_the_key_can_come_from_the_keychain(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(api_rival, "_keychain_command", lambda: [sys.executable, "-c", f"print({KEY!r})"])
    assert api_rival.key() == (KEY, "the system keychain")
    monkeypatch.setattr(api_rival, "_keychain_command", lambda: [sys.executable, "-c", "raise SystemExit(44)"])
    assert api_rival.key() == ("", "")
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    assert api_rival.key()[1] == "the OPENAI_API_KEY environment variable"


def test_a_claude_run_says_when_it_bills_an_api_key(duel):  # noqa: F811
    said = "bills this run to that API key"
    assert said not in duel.run("--agent", "security").stdout
    assert said in duel.run("--agent", "security", ANTHROPIC_API_KEY="stand-in").stdout
    assert said not in duel.run("--agent", "security", ANTHROPIC_API_KEY="stand-in", CLAUDE_CODE_USE_VERTEX="1").stdout


def test_the_dashboard_offers_it_once_there_is_a_key(openai):
    status = json.loads(openai.run("--rival-status").stdout)
    assert status["installed"] == ["claude", "openai"] and status["tools"]["openai"] == "OpenAI"
    assert "your own API key" in status["notices"]["openai"] and status["problems"]["openai"] == ""
    r = openai.run("--rival-status", OPENAI_API_KEY="")
    status = json.loads(r.stdout)
    assert status["installed"] == ["claude"] and "No OpenAI API key was found" in status["problems"]["openai"]
    assert not openai.calls  # looking at the setting asks OpenAI nothing
    nowhere(openai, r)
