#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
secret_scrubber_realtime — PostToolUse/Write|Edit|MultiEdit|Bash|Agent|Read hook
                         — PreToolUse/Bash|WebFetch hook (sync, --pre, blocking)

Post-mode: hides secrets in tool output before the model sees it (Claude Code replaces the
           result with the copy printed here), and redacts secrets from high-risk files the
           moment they are written. SAMURAI_HIDE_SECRETS=0 goes back to logging only.
           Claude Code offers no replacement for a command that FAILED: its output is not covered.
Pre-mode:  blocks Bash/WebFetch commands that carry db_connection_string or
           internal_ip patterns with an outbound indicator.  SECRET_SCRUBBER_BLOCK
           env controls staging: shadow (default) = log only; 1 = enforce (exit 2).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import select
import shutil
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# Stdlib only: this hook ships to customers, whose machines have no ~/.claude/scripts.
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

_REPO_ROOT     = Path(os.environ.get("SAMURAI_ROOT") or os.environ.get("ORDER_SAMURAI_ROOT") or Path(__file__).resolve().parent.parent)
CLAUDE_ROOT    = Path.home() / ".claude"
DATA           = CLAUDE_ROOT / "data"
QUARANTINE     = DATA / "quarantine" / "secrets"
LOG            = DATA / "secret_scrubber_realtime.jsonl"
ALLOWLIST_PATH = CLAUDE_ROOT / "config" / "exfil_allowlist.json"

# Exfiltration patterns
EXFILTRATION_PATTERNS = [
    {
        "name": "db_connection_string",
        "pattern": re.compile(r"\b(?:postgres|mysql|mongodb)://[a-zA-Z0-9_\-\.\+]+:[^@\s]{1,4096}@[a-zA-Z0-9_\-\.:/]+\b")
    },
    {
        # The forms the pattern above misses: postgresql://, and a driver suffix (mongodb+srv://,
        # postgresql+psycopg2://). The bound keeps hostile input from taking quadratic time.
        "name": "db_connection_string",
        "pattern": re.compile(
            r"\b(?:postgresql|(?:postgres(?:ql)?|mysql|mongodb)\+[a-zA-Z0-9_]+)://"
            r"[a-zA-Z0-9_\-\.\+]+:[^@\s]{1,4096}@[a-zA-Z0-9_\-\.:/]+\b")
    },
    {
        # After the links: redacting the address first would break up a link and leave its password.
        "name": "internal_ip",
        "pattern": re.compile(r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3})\b")
    },
    {
        "name": "internal_path",
        "pattern": re.compile(r"(?:\\\\[A-Za-z0-9_\-\.]+\\[A-Za-z0-9_\-\.\$\\]+)|(?i:C:\\Users\\[A-Za-z0-9_\-\.]+\\AppData)|(?i:C:\\Users\\[A-Za-z0-9_\-\.]+\\(?:\.ssh|\.aws|\.kube|\.gitconfig|\.env)\b)")
    }
]

def _build_patterns():
    # Secret patterns ship beside this hook; SAMURAI_ROOT may point at a state-only dir.
    standard = []
    try:
        code_root = str(Path(__file__).resolve().parent.parent)
        if code_root not in sys.path:
            sys.path.insert(0, code_root)
        from agentica_core.verify_secrets import SECRET_PATTERNS
        for rx, name in SECRET_PATTERNS:
            standard.append({"name": name, "pattern": re.compile(rx)})
    except Exception:
        pass
    return EXFILTRATION_PATTERNS + standard

PATTERNS = _build_patterns()

# Logged but left readable: an address or a path is not a credential, and hiding it would
# break ordinary work.
_LOG_ONLY = frozenset({"internal_ip", "internal_path"})
# The guard refuses a tool call that carries this text, so a placeholder the model read
# cannot be written over the real value.
_PLACEHOLDER = "[hidden by Order Samurai: {}]"
_WITHHELD = "[output withheld by Order Samurai: the secret check failed or took too long]"
_NOT_TEXT = frozenset({"base64", "type"})  # response fields the model does not read as text
_CONTENT = frozenset({"stdout", "stderr", "content", "text", "output", "source"})
# Inside the hook's 10 s: Claude Code shows the original output if we are killed.
_HIDE_LIMIT_S = 6.0
_LOG_LIMIT_S = 9.0  # counted from the start, hiding included
_STARTED = time.monotonic()

_OUTBOUND_RE = re.compile(r"\bcurl\b|\bwget\b|\bInvoke-WebRequest\b|\bhttps?://")

def _load_allowlist() -> list[str]:
    try:
        data = json.loads(ALLOWLIST_PATH.read_text(encoding="utf-8"))
        return [str(e) for e in data.get("allowed", [])]
    except Exception:
        return []

_EXFIL_ALLOWLIST: list[str] = _load_allowlist()

def _is_high_risk(path: Path) -> bool:
    try:
        rel = path.relative_to(CLAUDE_ROOT)
    except Exception:
        return False
    parts = rel.parts
    name  = path.name
    suf   = path.suffix.lower()

    if "memory" in parts and suf == ".md":
        return True
    if name in ("GLOBAL_LESSONS.md", "CLAUDE.md"):
        return True
    if parts and parts[0] == "data" and suf in (".log", ".jsonl", ".md"):
        return True
    if ".tmp" in parts and "intelligence" in parts and suf == ".md":
        return True
    return False

def _read_stdin() -> dict:
    try:
        raw = sys.stdin.read()
        return json.loads(raw) if raw.strip() else {}
    except Exception:
        return {}

def _strings(value):
    """Every string in a tool response as the agent saw it. Scanning the JSON form instead
    would escape quotes and newlines, and quoted passwords would no longer match."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, str):
                yield f'"{key}": "{item}"' if "\n" not in item else item
            else:
                yield from _strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings(item)


def _scan(text: str, patterns: list[tuple[str, re.Pattern]]) -> list[dict]:
    out: list[dict] = []
    for label, pattern in patterns:
        for m in pattern.finditer(text):
            out.append({
                "label":      label,
                "match_at":   m.start(),
                "secret_len": m.end() - m.start(),
            })
    return out

def _hiding_pattern(pattern: dict) -> re.Pattern:
    """The pattern used to hide. A private key cut off before its END line (head -5 key.pem)
    still counts as found by its first line; hiding must take the rest of the body too."""
    source = pattern["pattern"].pattern
    if pattern["name"] == "private_key" and source.endswith(")?"):
        return re.compile(source[:-2] + r"|[A-Za-z0-9+/=\s]*)")
    return pattern["pattern"]


def _hide(value):
    """A tool response of the same shape with every credential replaced by a placeholder."""
    if isinstance(value, dict):
        return {key: item if key in _NOT_TEXT else _hide(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_hide(item) for item in value]
    if not isinstance(value, str):
        return value
    for pattern in PATTERNS:
        label = pattern["name"]
        if label in _LOG_ONLY:
            continue
        marker = _PLACEHOLDER.format(label)
        if label == "generic_hardcoded_secret":  # keep the name, hide only the value
            value = pattern["pattern"].sub(lambda m: m.group(0).replace(m.group(2), marker), value)
        else:
            value = _hiding_pattern(pattern).sub(lambda m: marker, value)
    return value


def _withhold(value, key=None):
    """The same shape with its text removed, for when the check could not be completed."""
    if isinstance(value, dict):
        return {k: _withhold(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [_withhold(v, key) for v in value]
    return _WITHHELD if isinstance(value, str) and value and (key is None or key in _CONTENT) else value


def _secret_labels(value) -> list[str]:
    patterns = [(p["name"], p["pattern"]) for p in PATTERNS if p["name"] not in _LOG_ONLY]
    return [f["label"] for f in _scan("\n".join(_strings(value)), patterns)]


def _replacement(response) -> dict | None:
    """What to print so that the model never sees a secret in response; None when it has none."""
    labels = _secret_labels(response)
    if not labels:
        return None
    hidden = _hide(response)
    if _secret_labels(hidden):  # a match _hide could not reach, such as one across two fields
        hidden = _withhold(response)
    kinds = ", ".join(sorted(set(labels)))
    return {"hookSpecificOutput": {
        "hookEventName": "PostToolUse", "updatedToolOutput": hidden,
        "additionalContext": f"Order Samurai hid {len(labels)} secret(s) in this output ({kinds}). The real "
                             "values are unchanged where they are stored. Do not copy a placeholder into a "
                             "file or command: refer to the secret by its variable name instead."}}


def _hide_secrets(response) -> None:
    """Print the replacement for a tool response. The work runs in a child process, because a
    slow regex cannot be interrupted from inside: on any failure or a timeout the output is
    withheld rather than shown unchecked."""
    if os.environ.get("SAMURAI_HIDE_SECRETS") == "0":
        return
    answer = None
    try:
        reader, writer = os.pipe()
        child = os.fork()
        if child == 0:
            try:
                os.close(reader)
                with os.fdopen(writer, "wb") as out:
                    out.write(json.dumps(_replacement(response)).encode("utf-8"))
                os._exit(0)
            finally:
                os._exit(1)
        os.close(writer)
        try:
            answer = _read_until_closed(reader, _HIDE_LIMIT_S)
        finally:
            os.close(reader)
            try:
                os.kill(child, signal.SIGKILL)
            except OSError:
                pass
            os.waitpid(child, 0)
        document = json.loads(answer)
    except Exception:
        document = {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": _withhold(response)}}
    if document is not None:
        sys.stdout.write(json.dumps(document) + "\n")
        sys.stdout.flush()


def _log_in_time() -> bool:
    """Go on in a child process that is stopped before the hook's own limit, so that a slow scan
    for the log can't cost us the answer already printed. True in the process that does the scan."""
    try:
        child = os.fork()
    except OSError:
        return True
    if child == 0:
        return True
    while time.monotonic() - _STARTED < _LOG_LIMIT_S:
        if os.waitpid(child, os.WNOHANG)[0]:
            return False
        time.sleep(0.01)
    os.kill(child, signal.SIGKILL)
    os.waitpid(child, 0)
    return False


def _read_until_closed(fd: int, limit_s: float) -> bytes:
    deadline = time.monotonic() + limit_s
    chunks = []
    while True:
        ready, _, _ = select.select([fd], [], [], max(0.0, deadline - time.monotonic()))
        if not ready:
            raise TimeoutError
        chunk = os.read(fd, 65536)
        if not chunk:
            return b"".join(chunks)
        chunks.append(chunk)


def _redact_in_place(path: Path, patterns: list[tuple[str, re.Pattern]]) -> int:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return 0

    redacted = text
    bytes_redacted = 0
    for label, pattern in patterns:
        def _repl(m, _label=label):
            nonlocal bytes_redacted
            bytes_redacted += m.end() - m.start()
            return f"[REDACTED:{_label}:{m.end()-m.start()}b]"
        redacted = pattern.sub(_repl, redacted)

    if redacted == text:
        return 0

    stamp = datetime.now().strftime("%Y-%m-%d")
    qdir  = QUARANTINE / stamp
    try:
        qdir.mkdir(parents=True, exist_ok=True)
        rel = path.relative_to(CLAUDE_ROOT)
        qpath = qdir / str(rel).replace("\\", "_").replace("/", "_")
        qpath = qpath.with_name(qpath.name + f".{int(datetime.now().timestamp())}")
        shutil.copy2(path, qpath)
    except Exception:
        return 0

    try:
        path.write_text(redacted, encoding="utf-8")
    except Exception:
        return 0

    return bytes_redacted

def _append_jsonl(file_path: Path, entry: dict):
    """One write in append mode: hooks that overlap cannot drop each other's rows."""
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        row = (json.dumps(entry) + "\n").encode("utf-8")
        if _ends_mid_line(file_path):
            row = b"\n" + row
        with open(file_path, "ab", buffering=0) as f:
            f.write(row)
    except OSError:
        pass


def _ends_mid_line(file_path: Path) -> bool:
    try:
        with open(file_path, "rb") as f:
            f.seek(-1, os.SEEK_END)
            return f.read(1) != b"\n"
    except OSError:  # missing, empty or unreadable
        return False

def _log_pre_event(tool_name: str, findings: list[str], action: str) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": int(datetime.now().timestamp()),
        "mode":      "pre",
        "tool":      tool_name,
        "labels":    findings,
        "action":    action,
    }
    try:
        from jsonl_append import append_jsonl  # type: ignore
        append_jsonl(LOG, entry)
    except Exception:
        try:
            with LOG.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except OSError:
            pass


def _emit_chain14_pre(tool_name: str, labels: str, action: str) -> None:
    repo_root = _REPO_ROOT
    event_log = repo_root / "state" / "kill_chain_events.jsonl"
    timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    if not timestamp.endswith("Z"):
        timestamp += "Z"
    event_entry = {
        "ts":                timestamp,
        "chain_id":          14,
        "event_type":        "model_exfiltration",
        "detail":            f"Matched exfil patterns: {labels}",
        "source":            f"secret_scrubber_realtime: {tool_name} (pre-block)",
        "remediation_action": action,
        "confidence":        1.0,
    }
    try:
        from jsonl_append import append_jsonl  # type: ignore
        append_jsonl(event_log, event_entry)
    except Exception:
        _append_jsonl(event_log, event_entry)


def _run_pre() -> None:
    """PreToolUse BLOCK mode — scan Bash/WebFetch inputs for potential exfil."""
    try:
        payload = _read_stdin()
        if not payload:
            return

        tool_name = payload.get("tool_name") or payload.get("toolName") or ""
        tool_input = payload.get("tool_input") or {}

        block_mode = os.environ.get("SECRET_SCRUBBER_BLOCK", "shadow").lower()
        if block_mode == "0":
            return

        inherently_outbound = False
        if tool_name in ("Bash", "bash"):
            text_to_scan = str(tool_input.get("command", ""))
        elif tool_name in ("WebFetch", "web_fetch"):
            url    = str(tool_input.get("url", ""))
            prompt = str(tool_input.get("prompt", ""))
            text_to_scan = f"{url} {prompt}"
            inherently_outbound = True
        else:
            return

        if not text_to_scan.strip():
            return

        # Allowlist: if a destination token matches, pass through
        for allowed in _EXFIL_ALLOWLIST:
            if allowed in text_to_scan:
                return

        # Only block on db_connection_string or internal_ip (internal_path = log-only)
        block_findings = [
            p["name"]
            for p in EXFILTRATION_PATTERNS
            if p["name"] in ("db_connection_string", "internal_ip")
            and p["pattern"].search(text_to_scan)
        ]
        if not block_findings:
            return

        # Outbound indicator required for Bash; WebFetch is inherently outbound
        if not inherently_outbound and not _OUTBOUND_RE.search(text_to_scan):
            return

        labels = ", ".join(block_findings)

        if block_mode == "shadow":
            _log_pre_event(tool_name, block_findings, "would_block")
            sys.stderr.write(
                f"[secret_scrubber_realtime] shadow: would_block exfil via {tool_name} ({labels}).\n"
            )
            return

        # Enforce: block_mode == "1"
        _log_pre_event(tool_name, block_findings, "blocked")
        _emit_chain14_pre(tool_name, labels, "blocked")
        reason = f"Potential data exfiltration blocked: detected {labels} with outbound indicator."
        sys.stdout.write(json.dumps({"permissionDecision": "deny", "reason": reason}) + "\n")
        sys.stdout.flush()
        sys.exit(2)

    except SystemExit:
        raise
    except Exception:
        pass  # fail-open on any exception


def main() -> None:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--pre", action="store_true")
    args, _ = parser.parse_known_args()
    if args.pre:
        _run_pre()
        return

    payload = _read_stdin()
    tool_name = payload.get("tool_name") or payload.get("toolName") or ""
    
    is_write = tool_name in ("Write", "Edit", "MultiEdit")
    is_output = tool_name in ("Bash", "Agent", "Read", "bash", "agent", "read")
    
    if not is_write and not is_output:
        return

    text_to_scan = ""
    source_name = ""
    
    if is_write:
        fp = (payload.get("tool_input") or {}).get("file_path", "")
        if not fp:
            return
        path = Path(fp)
        if not path.exists():
            return
        if not _is_high_risk(path):
            return
        try:
            text_to_scan = path.read_text(encoding="utf-8", errors="replace")
            source_name = path.name
        except Exception:
            return
    else:
        res = payload.get("tool_response") or payload.get("toolOutput") or ""
        _hide_secrets(res)
        if not _log_in_time():
            return
        text_to_scan = "\n".join(_strings(res))
        source_name = f"{tool_name} output"

    if not text_to_scan.strip():
        return

    patterns_to_check = [(p["name"], p["pattern"]) for p in PATTERNS]
    findings = _scan(text_to_scan, patterns_to_check)
    if not findings:
        return

    bytes_redacted = 0
    if is_write:
        bytes_redacted = _redact_in_place(path, patterns_to_check)
        if bytes_redacted == 0:
            return
    else:
        bytes_redacted = sum(f["secret_len"] for f in findings)

    DATA.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp":      int(datetime.now().timestamp()),
        "file":           str(path.relative_to(CLAUDE_ROOT)) if is_write else source_name,
        "findings_count": len(findings),
        "bytes_redacted": bytes_redacted,
        "labels":         [f["label"] for f in findings],
    }
    try:
        with LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        pass

    exfil_labels = {"internal_ip", "db_connection_string", "internal_path"}
    exfil_findings = [f for f in findings if f["label"] in exfil_labels]
    
    if exfil_findings:
        # Pinned to Order Samurai's own state/, as _emit_chain14_pre is: a cwd-relative
        # path dropped untracked state/ folders into the user's project.
        event_log = _REPO_ROOT / "state" / "kill_chain_events.jsonl"
        timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        if not timestamp.endswith("Z"):
            timestamp += "Z"
            
        event_entry = {
            "ts": timestamp,
            "chain_id": 14,
            "event_type": "model_exfiltration",
            "detail": f"Matched exfil patterns: {', '.join(set(f['label'] for f in exfil_findings))}",
            "source": f"secret_scrubber_realtime: {source_name}",
            "remediation_action": "redacted" if is_write else "logged",
            "confidence": 1.0
        }
        
        _append_jsonl(event_log, event_entry)

    sys.stderr.write(
        f"[secret_scrubber_realtime] detected {len(findings)} matches in {source_name} "
        f"({', '.join(set(f['label'] for f in findings))}).\n"
    )

if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
