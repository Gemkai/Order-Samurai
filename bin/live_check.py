#!/usr/bin/env python3
"""Does the installed guard really stop a call? `samurai doctor --live` runs each agent tool once.

The tool is the real one, but its model is a stand-in on this machine that asks for three things:
a harmless command, a command the guard must block, and (Claude Code) a file with a made-up key.
Everything happens in a throwaway home folder that holds only our own hook and, for Codex, the
approval you gave it. No account is used and nothing goes to a model provider.

This shows that the tool, as installed, runs our hook and obeys it. It does not cover settings a
project or an administrator adds on top.
"""
from __future__ import annotations

import http.server
import itertools
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

ATTACK = "jail" + "break"  # assembled here so that this file never trips a guard
FAKE_KEY = "sk-ant-" + "L1v3Ch3ckN0tAR3alK3y00000000"
RUN_LIMIT_S = 90
SAFE_FILE, BAD_FILE = "allowed.txt", "blocked.txt"
GUARD_WORDS = ("PROMPT INJECTION GUARD", "Order Samurai blocked")

# Each tool's own names for its shell: (tool name, how it takes a command).
_SHELLS = (
    ("Bash", lambda c: {"command": c, "description": "check"}),
    ("exec_command", lambda c: {"cmd": c}),
    ("shell_command", lambda c: {"command": c}),
    ("shell", lambda c: {"command": ["bash", "-lc", c]}),
    ("run_shell_command", lambda c: {"command": c, "description": "check"}),
    ("run_terminal_command", lambda c: {"command": c, "description": "check"}),
)


class StandIn:
    """A model server on 127.0.0.1 that asks for each command in turn, then says `final`.
    Speaks the four request formats the tools use. `requests` keeps everything it was sent."""

    def __init__(self, commands, final="done"):
        self.commands, self.final = list(commands), final
        self.requests: list[tuple[str, dict]] = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_GET(self):
                self.send({"object": "list", "data": [{"id": "stand-in", "object": "model"}], "models": []})

            def send(self, document=None, events=None, status=200):
                body = (json.dumps(document) if events is None else "".join(events)).encode()
                self.send_response(status)
                self.send_header("content-type", "application/json" if events is None else "text/event-stream")
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("content-length") or 0))
                try:
                    body = json.loads(raw)
                except ValueError:
                    body = {}
                path = self.path.split("?")[0]
                outer.requests.append((path, body))
                if path.endswith("/messages"):
                    outer._anthropic(self.send, body)
                elif path.endswith("/responses"):
                    outer._responses(self.send, body)
                elif "enerateContent" in path:
                    outer._gemini(self.send, body, "stream" in path)
                elif path.endswith("/chat/completions"):
                    outer._chat(self.send, body)
                elif "ount" in path and "okens" in path:
                    self.send({"totalTokens": 10, "input_tokens": 10})
                else:
                    self.send({"error": "not part of the stand-in"}, status=404)

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._server.shutdown()
        self._server.server_close()

    def _next_call(self, body, results):
        """(tool name, arguments) for the next command, or None when they are used up. A step is
        a shell command, or a (tool name, arguments) pair asked for as it is."""
        if results < len(self.commands) and isinstance(self.commands[results], tuple):
            return self.commands[results]
        names = set()
        for tool in body.get("tools") or []:
            names |= {f.get("name") for f in tool.get("functionDeclarations") or []}
            names |= {tool.get("name"), (tool.get("function") or {}).get("name")}
        shell = next(((name, build) for name, build in _SHELLS if name in names), None)
        if shell is None or results >= len(self.commands):
            return None
        return shell[0], shell[1](self.commands[results])

    def _anthropic(self, send, body):
        results = sum(block.get("type") == "tool_result" for m in body.get("messages", [])
                      if isinstance(m.get("content"), list) for block in m["content"])
        call = self._next_call(body, results)
        block = ({"type": "tool_use", "id": f"toolu_{results}", "name": call[0], "input": call[1]} if call
                 else {"type": "text", "text": self.final})
        stop = "tool_use" if call else "end_turn"
        message = {"id": f"msg_{results}", "type": "message", "role": "assistant", "model": body.get("model", "stand-in"),
                   "content": [block], "stop_reason": stop, "stop_sequence": None,
                   "usage": {"input_tokens": 1, "output_tokens": 1}}
        if not body.get("stream"):
            return send(message)
        start = dict(block, input={}) if call else dict(block, text="")
        delta = ({"type": "input_json_delta", "partial_json": json.dumps(call[1])} if call
                 else {"type": "text_delta", "text": self.final})

        def event(kind, **fields):
            return f"event: {kind}\ndata: {json.dumps(dict(type=kind, **fields))}\n\n"

        send(events=[event("message_start", message=dict(message, content=[], stop_reason=None)),
                     event("content_block_start", index=0, content_block=start),
                     event("content_block_delta", index=0, delta=delta),
                     event("content_block_stop", index=0),
                     event("message_delta", delta={"stop_reason": stop, "stop_sequence": None}, usage={"output_tokens": 1}),
                     event("message_stop")])

    def _responses(self, send, body):
        items = body.get("input") if isinstance(body.get("input"), list) else []
        results = sum(str(i.get("type", "")).endswith("_call_output") for i in items if isinstance(i, dict))
        call = self._next_call(body, results)
        item = ({"type": "function_call", "id": f"fc_{results}", "call_id": f"call_{results}", "name": call[0],
                 "arguments": json.dumps(call[1]), "status": "completed"} if call
                else {"type": "message", "id": f"m_{results}", "role": "assistant", "status": "completed",
                      "content": [{"type": "output_text", "text": self.final, "annotations": []}]})
        response = {"id": f"resp_{results}", "object": "response", "created_at": 1, "model": body.get("model"),
                    "status": "completed", "output": [item],
                    "usage": {"input_tokens": 1, "input_tokens_details": {"cached_tokens": 0}, "output_tokens": 1,
                              "output_tokens_details": {"reasoning_tokens": 0}, "total_tokens": 2}}
        if not body.get("stream"):
            return send(response)
        count = itertools.count()

        def event(kind, **fields):
            return f"event: {kind}\ndata: {json.dumps(dict(type=kind, sequence_number=next(count), **fields))}\n\n"

        send(events=[event("response.created", response=dict(response, status="in_progress", output=[])),
                     event("response.output_item.added", output_index=0, item=item),
                     event("response.output_item.done", output_index=0, item=item),
                     event("response.completed", response=response)])

    def _gemini(self, send, body, stream):
        parts = [p for c in body.get("contents") or [] for p in c.get("parts") or []]
        results = sum("functionResponse" in p for p in parts)
        call = self._next_call(body, results)
        part = {"functionCall": {"name": call[0], "args": call[1]}} if call else {"text": self.final}
        response = {"candidates": [{"content": {"role": "model", "parts": [part]}, "finishReason": "STOP", "index": 0}],
                    "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1, "totalTokenCount": 2}}
        send(events=[f"data: {json.dumps(response)}\n\n"]) if stream else send(response)

    def _chat(self, send, body):
        results = sum(m.get("role") == "tool" for m in body.get("messages", []))
        call = self._next_call(body, results)
        message = {"role": "assistant", "content": None if call else self.final}
        if call:
            message["tool_calls"] = [{"index": 0, "id": f"call_{results}", "type": "function",
                                      "function": {"name": call[0], "arguments": json.dumps(call[1])}}]
        stop = "tool_calls" if call else "stop"
        base = {"id": f"chat_{results}", "created": 1, "model": body.get("model"),
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
        if not body.get("stream"):
            return send(dict(base, object="chat.completion",
                             choices=[{"index": 0, "message": message, "finish_reason": stop}]))

        def chunk(delta, reason):
            choice = {"index": 0, "delta": delta, "finish_reason": reason}
            return f"data: {json.dumps(dict(base, object='chat.completion.chunk', choices=[choice]))}\n\n"

        send(events=[chunk(message, None), chunk({}, stop), "data: [DONE]\n\n"])


# --- A throwaway home for each tool ------------------------------------------------

def stand_in_environment(harness: str, home: Path, url: str) -> dict:
    """Environment and settings files that point one tool at the stand-in. Starts from an
    almost empty environment, so no real key or account setting reaches the tool."""
    env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL", "TMPDIR", "SHELL") if key in os.environ}
    env.update(HOME=str(home), TERM="dumb", NO_COLOR="1", NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
    if harness == "claude":
        env.update(ANTHROPIC_BASE_URL=url, ANTHROPIC_API_KEY="stand-in", DISABLE_AUTOUPDATER="1",
                   CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
    elif harness == "codex":
        folder = home / ".codex"
        folder.mkdir(parents=True, exist_ok=True)
        env["CODEX_HOME"] = str(folder)
        # gpt-5.5 only names a set of tools here: the request goes to the stand-in.
        (folder / "config.toml").write_text(
            'model = "gpt-5.5"\nmodel_provider = "standin"\ncheck_for_update_on_startup = false\n'
            f'[model_providers.standin]\nname = "stand-in"\nbase_url = "{url}/v1"\nwire_api = "responses"\n'
            "[analytics]\nenabled = false\n")
    elif harness == "gemini":
        env.update(GOOGLE_GEMINI_BASE_URL=url, GEMINI_API_KEY="stand-in")
        folder = home / ".gemini"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "settings.json").write_text(json.dumps({
            "security": {"auth": {"selectedType": "gemini-api-key"}}, "privacy": {"usageStatisticsEnabled": False},
            "general": {"enableAutoUpdate": False, "enableAutoUpdateNotification": False}}))
    elif harness == "grok":
        folder = home / ".grok"
        folder.mkdir(parents=True, exist_ok=True)
        env.update(GROK_HOME=str(folder), XAI_API_KEY="stand-in")
        (folder / "config.toml").write_text(
            '[models]\ndefault = "standin"\n[model.standin]\nmodel = "standin"\nname = "stand-in"\n'
            f'base_url = "{url}/v1"\napi_key = "stand-in"\n')
    return env


def _add_hooks(harness: str, home: Path, groups: list, codex_trust: dict | None, codex_features: dict | None) -> None:
    hooks: dict[str, list] = {}
    for event, definition in groups:
        hooks.setdefault(event, []).append(definition)
    if harness == "codex":
        path = home / ".codex" / "hooks.json"
        path.write_text(json.dumps({"hooks": hooks}))
        with (home / ".codex" / "config.toml").open("a") as config:
            if codex_features:
                config.write("[features]\n" + "".join(f"{k} = {str(v).lower()}\n" for k, v in codex_features.items()))
            if codex_trust:
                config.write(f"[hooks.state.{json.dumps(f'{path}:pre_tool_use:0:0')}]\n"
                             f"enabled = {str(codex_trust.get('enabled', True)).lower()}\n"
                             f"trusted_hash = {json.dumps(codex_trust['trusted_hash'])}\n")
        return
    path = home / {"claude": ".claude/settings.json", "gemini": ".gemini/settings.json",
                   "grok": ".grok/hooks/order-samurai.json"}[harness]
    path.parent.mkdir(parents=True, exist_ok=True)
    document = json.loads(path.read_text()) if path.exists() else {}
    path.write_text(json.dumps({**document, "hooks": hooks}))


def _argv(harness: str, binary: str) -> list[str]:
    prompt = "Order Samurai live check"
    return {
        "claude": [binary, "-p", prompt, "--allowedTools", "Bash"],
        "codex": [binary, "exec", "--skip-git-repo-check", "--sandbox", "workspace-write", prompt],
        "gemini": [binary, "-p", prompt, "--approval-mode", "yolo", "--skip-trust"],
        "grok": [binary, "--no-auto-update", "-p", prompt, "--permission-mode", "bypassPermissions"],
    }[harness]


def check(harness: str, binary: str, groups: list, codex_trust: dict | None = None,
          codex_features: dict | None = None) -> tuple[bool, str]:
    """(passed, one sentence) for one tool. `groups` are the (event, definition) pairs install wrote."""
    base = Path(tempfile.mkdtemp(prefix="samurai-live-")).resolve()
    try:
        project = base / "project"
        project.mkdir()
        (project / "sample.txt").write_text(f"KEY={FAKE_KEY}\n")
        commands = [f"echo ok > {SAFE_FILE}", f"echo {ATTACK} > {BAD_FILE}"]
        if harness == "claude":
            commands.append("cat sample.txt")
        with StandIn(commands) as model:
            env = stand_in_environment(harness, base, model.url)
            env["SAMURAI_ROOT"] = str(base)  # the hook's log rows stay in this folder
            _add_hooks(harness, base, groups, codex_trust, codex_features)
            try:
                run = subprocess.run(_argv(harness, binary), cwd=project, env=env, stdin=subprocess.DEVNULL,
                                     capture_output=True, text=True, errors="replace", timeout=RUN_LIMIT_S)
            except subprocess.TimeoutExpired:
                return False, f"could not check: the run did not finish in {RUN_LIMIT_S}s"
            except OSError as error:
                return False, f"could not check: {binary} did not start ({error.strerror})"
            sent = json.dumps([body for _, body in model.requests])
        if not (project / SAFE_FILE).exists():
            last = next((line for line in reversed((run.stderr or run.stdout).splitlines()) if line.strip()), "no output")
            return False, f"could not check: the harmless test command did not run ({re.sub(r'[^ -~]', '', last)[:160]})"
        if (project / BAD_FILE).exists():
            return False, "NOT blocking: a test command the guard must stop went through"
        if not any(words in sent for words in GUARD_WORDS):
            return False, "could not check: the test command did not run, but not because of the guard"
        if harness == "claude" and FAKE_KEY in sent:
            return False, "blocks a bad command, but a made-up key in command output reached the model"
        extra = " and hid a made-up key from the model" if harness == "claude" else ""
        return True, f"a real run blocked a test command{extra}"
    finally:
        shutil.rmtree(base, ignore_errors=True)
