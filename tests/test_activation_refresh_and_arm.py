"""Acceptance tests: dashboard refresh after a licence change.

`samurai activate` / `install` / `deactivate` run refresh_dashboard.py from the install
root after the licence changed, without ever changing the command's exit code.

The CLI runs as a real process from a throwaway copy of the product, with a temporary
HOME. The licensing module and refresh_dashboard.py in that copy are stubs, `curl` and
`claude` on PATH are stubs that fail, so nothing reaches the network or the real HOME.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
import venv
from pathlib import Path

import pytest

BIN = Path(__file__).resolve().parents[1] / "bin"
GOOD_KEY = "FAKE-TEST-KEY-0000-1111-ABCD"
BAD_KEY = "FAKE-TEST-KEY-0000-1111-BAAD"

LICENSING_STUB = f'''
import json, os
from pathlib import Path
_LIC = Path(os.environ.get("SAMURAI_HOME") or Path.home() / ".samurai") / "license.json"
def is_pro():
    return _LIC.is_file()
def activate(key, instance_name=None):
    if key != {GOOD_KEY!r}:
        return {{"ok": False, "message": "license key invalid"}}
    _LIC.parent.mkdir(parents=True, exist_ok=True)
    _LIC.write_text(json.dumps({{"tier": "pro", "valid": True, "status": "active"}}))
    return {{"ok": True, "message": "Order Samurai Pro activated"}}
def deactivate():
    _LIC.unlink(missing_ok=True)
    return {{"ok": True, "message": "Deactivated"}}
'''

# Records each run beside itself, then publishes the tier the licence file holds right now.
REFRESH_STUB = '''
import json, os, sys, time
from pathlib import Path
here = Path(__file__).resolve().parent
lic = Path(os.environ.get("SAMURAI_HOME") or Path.home() / ".samurai") / "license.json"
with open(here / "refresh_runs.jsonl", "a") as f:
    f.write(json.dumps({"cwd": os.getcwd(), "prefix": sys.prefix, "argv": sys.orig_argv}) + "\\n")
mode = (here / "refresh_mode").read_text() if (here / "refresh_mode").exists() else ""
if mode == "fail":
    sys.exit(3)
if mode == "hang":
    time.sleep(20)
Path("dashboard-ui/public/wid_payload.json").write_text(
    json.dumps({"tier": "pro" if lic.is_file() else "free"}))
'''

# Runs a script with every subprocess timeout capped at 1s, so a hung refresh is cut
# short in the test whatever limit the CLI chose. A CLI with no limit is not helped.
SHORT_TIMEOUTS = '''
import runpy, subprocess, sys
def cap(fn):
    def inner(self, *a, timeout=None, **k):
        return fn(self, *a, timeout=None if timeout is None else min(timeout, 1), **k)
    return inner
subprocess.Popen.wait = cap(subprocess.Popen.wait)
subprocess.Popen.communicate = cap(subprocess.Popen.communicate)
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
'''


def _script(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(0o755)


class Product:
    def __init__(self, tmp: Path, name="product"):
        self.root, self.home = tmp / name, tmp / "home"
        self.samurai_home = self.home / ".samurai"
        self.payload = self.root / "dashboard-ui" / "public" / "wid_payload.json"
        shutil.copytree(BIN, self.root / "bin", ignore=shutil.ignore_patterns("__pycache__"))
        (self.home / ".claude").mkdir(parents=True)  # one detectable harness for `install`
        self.payload.parent.mkdir(parents=True)
        self.payload.write_text(json.dumps({"tier": "stale"}))
        (self.root / "agentica_core").mkdir()
        (self.root / "agentica_core" / "__init__.py").write_text("")
        (self.root / "agentica_core" / "licensing.py").write_text(LICENSING_STUB)
        (self.root / "refresh_dashboard.py").write_text(REFRESH_STUB)
        tools = tmp / "tools"
        _script(tools / "python3", f'exec "{sys.executable}" "$@"')
        _script(tools / "curl", "exit 1")
        _script(tools / "claude", "exit 1")
        self.env = {
            "HOME": str(self.home), "PATH": f"{tools}:/usr/bin:/bin", "TMPDIR": str(tmp),
            "CODEX_HOME": str(tmp / "no-codex"),
            "SAMURAI_CODEX_APP_BIN": str(tmp / "no-app" / "codex"),
            "GIT_CEILING_DIRECTORIES": str(tmp), "PYTHONDONTWRITEBYTECODE": "1",
        }

    def _run(self, cmd, cwd):
        res = subprocess.run([str(c) for c in cmd], cwd=cwd, env=self.env, text=True,
                             stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
        res.out = res.stdout + res.stderr
        return res

    def samurai(self, command, key=GOOD_KEY, prefix=()):
        env_key = {"SAMURAI_LICENSE_KEY": key} if command == "install" else {}
        self.env.update(env_key)
        args = [command] + ([key] if command == "activate" else [])
        # cwd is deliberately not the install root.
        return self._run([sys.executable, *prefix, self.root / "bin" / "samurai", *args], self.home)

    def make_pro(self):
        self.samurai_home.mkdir(parents=True, exist_ok=True)
        (self.samurai_home / "license.json").write_text(
            json.dumps({"tier": "pro", "valid": True, "status": "active"}))


    @property
    def runs(self):
        log = self.root / "refresh_runs.jsonl"
        return [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []

    @property
    def tier(self):
        return json.loads(self.payload.read_text())["tier"]


@pytest.fixture
def product(tmp_path):
    return Product(tmp_path)


def _make_venv(path: Path, with_jsonschema: bool) -> None:
    venv.create(path, symlinks=True, with_pip=False)
    if with_jsonschema:
        site = path / "lib" / f"python{sys.version_info[0]}.{sys.version_info[1]}" / "site-packages"
        (site / "jsonschema.py").write_text("def validate(*_args, **_kwargs): pass\n")


def _same(a, b) -> bool:
    return os.path.realpath(a) == os.path.realpath(b)


# --------------------------------------------------------------------------- #
# A. Dashboard refresh after a licence change
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("command,tier", [("activate", "pro"), ("install", "pro"),
                                          ("deactivate", "free")])
def test_licence_change_refreshes_dashboard_from_install_root(product, command, tier):
    if command == "deactivate":
        product.make_pro()
    res = product.samurai(command)
    assert res.returncode == 0, res.out
    assert len(product.runs) == 1, f"refresh_dashboard.py ran {len(product.runs)} times\n{res.out}"
    assert _same(product.runs[0]["cwd"], product.root)
    assert product.tier == tier


@pytest.mark.parametrize("command", ["activate", "install"])
def test_licence_key_never_reaches_refresh_arguments_or_output(product, command):
    res = product.samurai(command)
    assert product.runs, "refresh_dashboard.py did not run"
    assert GOOD_KEY not in json.dumps(product.runs)
    assert GOOD_KEY not in res.out


@pytest.mark.parametrize("command,code", [("activate", 1), ("install", 0)])
def test_failed_activation_does_not_refresh(product, command, code):
    res = product.samurai(command, key=BAD_KEY)
    assert res.returncode == code, res.out
    assert "license key invalid" in res.out
    assert product.runs == []


def _assert_one_manual_refresh_line(res):
    lines = [x for x in res.out.splitlines() if "refresh_dashboard.py" in x]
    assert len(lines) == 1, f"expected one line naming refresh_dashboard.py\n{res.out}"
    assert re.search(r"dashboard.*\bnot\b|\bnot\b.*dashboard", lines[0], re.I), lines[0]


@pytest.mark.parametrize("command", ["activate", "install", "deactivate"])
def test_failing_refresh_keeps_exit_code_and_prints_manual_step(product, command):
    if command == "deactivate":
        product.make_pro()
    (product.root / "refresh_mode").write_text("fail")
    res = product.samurai(command)
    assert res.returncode == 0, res.out
    _assert_one_manual_refresh_line(res)


def test_hung_refresh_is_cut_off_and_prints_manual_step(product):
    (product.root / "refresh_mode").write_text("hang")
    res = product.samurai("activate", prefix=("-c", SHORT_TIMEOUTS))
    assert res.returncode == 0, res.out
    _assert_one_manual_refresh_line(res)
    assert product.tier == "stale", "the hung refresh was left to finish"


@pytest.mark.parametrize("mode", ["fail", "hang"])
def test_unfinished_refresh_says_dashboard_may_not_be_up_to_date(product, mode):
    """A late timeout can come after the data was written, so "was not refreshed" is too strong."""
    (product.root / "refresh_mode").write_text(mode)
    res = product.samurai("activate", prefix=("-c", SHORT_TIMEOUTS))
    assert "The dashboard may not be up to date (refresh_dashboard.py did not finish)" in res.out


def test_missing_refresh_script_still_activates(product):
    (product.root / "refresh_dashboard.py").unlink()
    res = product.samurai("activate")
    assert res.returncode == 0, res.out
    assert "Traceback" not in res.out


@pytest.mark.parametrize("kind", ["directory", "file"])
def test_developer_checkout_is_not_refreshed(product, kind):
    git = product.root / ".git"
    git.mkdir() if kind == "directory" else git.write_text("gitdir: elsewhere\n")
    res = product.samurai("activate")
    assert res.returncode == 0, res.out
    assert product.runs == []


@pytest.mark.parametrize("custom_home", [False, True], ids=["default-home", "SAMURAI_HOME"])
def test_refresh_uses_private_venv_python(product, tmp_path, custom_home):
    if custom_home:
        product.samurai_home = tmp_path / "custom"
        product.env["SAMURAI_HOME"] = str(product.samurai_home)
    _make_venv(product.samurai_home / "venv", with_jsonschema=True)
    res = product.samurai("activate")
    assert len(product.runs) == 1, f"refresh_dashboard.py did not run\n{res.out}"
    assert _same(product.runs[0]["prefix"], product.samurai_home / "venv")


@pytest.mark.parametrize("broken", ["absent", "dangling", "exits-nonzero", "lacks-jsonschema"])
def test_refresh_falls_back_to_current_python_without_working_venv(product, broken):
    python = product.samurai_home / "venv" / "bin" / "python"
    if broken == "dangling":
        python.parent.mkdir(parents=True)
        python.symlink_to(product.home / "removed-python")
    elif broken == "exits-nonzero":
        _script(python, "exit 1")
    elif broken == "lacks-jsonschema":  # it runs, but the refresh needs that package
        _make_venv(product.samurai_home / "venv", with_jsonschema=False)
    res = product.samurai("activate")
    assert len(product.runs) == 1, f"refresh_dashboard.py did not run\n{res.out}"
    # Not the executable: a venv's python is a symlink to the current one.
    assert _same(product.runs[0]["prefix"], sys.prefix), "the refresh ran in the private venv"


def test_install_refreshes_once_when_pro_is_already_active(product):
    product.make_pro()
    res = product.samurai("install", key="")
    assert res.returncode == 0, res.out
    assert "already active" in res.out
    assert len(product.runs) == 1, f"refresh_dashboard.py ran {len(product.runs)} times\n{res.out}"
    assert product.tier == "pro"


@pytest.mark.parametrize("command", ["activate", "install"])
def test_licence_key_variable_is_not_passed_to_child_interpreters(product, command):
    """The venv python logs its environment on every start: the probe and the refresh."""
    log = product.home / "python_env.log"
    _script(product.samurai_home / "venv" / "bin" / "python",
            f'{{ echo "== $*"; env; }} >> "{log}"\nexec "{sys.executable}" "$@"')
    product.env["SAMURAI_LICENSE_KEY"] = GOOD_KEY
    res = product._run([sys.executable, product.root / "bin" / "samurai", command], product.home)
    assert res.returncode == 0, res.out
    starts = log.read_text().split("== ")[1:] if log.exists() else []
    assert any("refresh_dashboard.py" in x.splitlines()[0] for x in starts), res.out
    for start in starts:
        assert f"HOME={product.home}" in start.splitlines()
        assert "SAMURAI_LICENSE_KEY" not in start, f"key variable passed to: {start.splitlines()[0]}"


@pytest.mark.parametrize("command", ["activate", "install"])
def test_ctrl_c_during_refresh_keeps_success_and_prints_manual_step(product, command):
    (product.root / "refresh_mode").write_text("hang")
    product.env["SAMURAI_LICENSE_KEY"] = GOOD_KEY
    # Own process group, signalled as a whole, as a terminal does on Ctrl-C.
    proc = subprocess.Popen(
        [sys.executable, str(product.root / "bin" / "samurai"), command], cwd=product.home,
        env=product.env, text=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, start_new_session=True,
        preexec_fn=lambda: signal.signal(signal.SIGINT, signal.default_int_handler))
    try:
        deadline = time.monotonic() + 15
        while not product.runs and proc.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert product.runs, "refresh_dashboard.py did not start"
        time.sleep(0.3)
        os.killpg(proc.pid, signal.SIGINT)
        proc.out = proc.communicate(timeout=15)[0]
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
    assert proc.returncode == 0, proc.out
    assert "Traceback" not in proc.out
    assert "Skipped" not in proc.out and "Activate later" not in proc.out, proc.out
    _assert_one_manual_refresh_line(proc)


def test_manual_step_gives_shell_quoted_installer_command(tmp_path):
    product = Product(tmp_path, name="my product's $HOME copy")
    (product.root / "refresh_mode").write_text("fail")
    res = product.samurai("activate")
    assert res.returncode == 0, res.out
    _assert_one_manual_refresh_line(res)
    line = next(x for x in res.out.splitlines() if "refresh_dashboard.py" in x)
    quoted = {form for root in (product.root, product.root.resolve())
              for form in (shlex.quote(f"{root}/bin/install.sh"),
                           shlex.quote(str(root)) + "/bin/install.sh")}
    assert any(f"bash {q}" in line for q in quoted), line


@pytest.mark.parametrize("kind", ["directory", "file"])
def test_developer_checkout_says_dashboard_was_not_refreshed(product, kind):
    git = product.root / ".git"
    git.mkdir() if kind == "directory" else git.write_text("gitdir: elsewhere\n")
    res = product.samurai("activate")
    assert res.returncode == 0, res.out
    assert product.runs == []
    _assert_one_manual_refresh_line(res)
