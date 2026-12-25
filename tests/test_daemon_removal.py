"""Acceptance tests: the Nightly Dojo and the Ronin background daemon are removed.

D1. The retired files do not ship, and no shipped script runs one of them.
D2. `samurai install` over an older installation deletes them and stops a running daemon.
D3. A PID that now belongs to another program is never signalled.
D4. No PID file, a bad one, a dead PID or a failing `ps`: install still succeeds.
D5. In a git checkout, install deletes no tracked file but still stops the daemon.
D6. `bin/ronin arm` says the daemon was removed and starts nothing.
D7. `disarm`, `status`, `propose` and `approve-hitl` still work (`promote`: test_ronin_promote_goal_sweep.py).
D8. No customer document or Pro feature list promises the Dojo or the daemon.

Everything runs on a copy of the product with a throwaway HOME. The old daemon is a small
stand-in script. Every process is started by the test, in its own session, and only those
sessions are cleaned up.
"""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RETIRED = (
    "bin/ronin-daemon.sh", "bin/dojo_overnight.sh", "bin/meditation_overnight.sh",
    "bin/register_meditation_overnight.sh", "bin/register_sensei_task.ps1", "bin/keiko_improvement.py",
    "bin/reap_stale_doing.py", "bin/skill_improvement_scan.py", "bin/stamp_dojo_timestamps.py",
    "prompts/dojo_cycle.md",
)
KEPT = ("bin/ronin", "bin/ronin-pillar", "bin/samurai", "prompts/meditation_cycle.md", "state/keep.json")
CLAIMS_STOP = re.compile(r"(?i)\bstopped\b[^\n]*daemon|daemon[^\n]*\bstopped\b")
GIT_ENV = {
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.test",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.test",
}

LICENSING_STUB = '''
import os
from pathlib import Path
def is_pro():
    return (Path(os.environ["SAMURAI_HOME"]) / "license.json").is_file()
'''

# A daemon of an earlier version: it starts an agent, which starts a command. None of them
# traps a signal or cleans up after another, so each one has to be stopped. $STUBBORN makes
# the agent and its command ignore SIGTERM.
DAEMON = """#!/usr/bin/env bash
bash -c '[ -n "${STUBBORN-}" ] && trap "" TERM
  echo $$ > "$OBS/agent"
  /bin/sleep 60 &
  echo $! > "$OBS/grandchild"
  wait' &
wait
"""


def _script(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)
    return path


def _alive(pid: int) -> bool:
    state = subprocess.run(["/bin/ps", "-o", "stat=", "-p", str(pid)], capture_output=True,
                           text=True, timeout=10).stdout.strip()
    return bool(state) and not state.startswith("Z")


def _wait(condition, seconds: float = 8.0) -> bool:
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    return True


class Older:
    """A copy of the product, holding what an earlier version left behind."""

    def __init__(self, tmp: Path, root: str = "my package"):
        self.tmp, self.obs, self.home = tmp, tmp / "obs", tmp / "Buyer Home"
        self.obs.mkdir(parents=True)
        (self.home / ".claude").mkdir(parents=True)
        self.root = self.home / ".samurai/core" if root == "web" else tmp / root
        self.pid_file = self.root / "state/daemon.pid"
        self.started: list[subprocess.Popen] = []
        self.stubs = tmp / "stubs"
        _script(self.stubs / "python3", f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
        for name in ("claude", "pip", "pip3", "npm", "curl"):
            _script(self.stubs / name, "#!/bin/sh\nexit 1\n")
        self.env = {
            "HOME": str(self.home), "SAMURAI_HOME": str(self.home / ".samurai"),
            "TMPDIR": str(tmp), "PATH": f"{self.stubs}:/usr/bin:/bin", "OBS": str(self.obs),
            "CODEX_HOME": str(tmp / "codex-home"),
            "SAMURAI_CODEX_APP_BIN": str(tmp / "no-app/codex"),
            "SAMURAI_APPLICATIONS_DIR": str(tmp / "no-apps"),
            "SAMURAI_NO_PROMPT": "1", "SAMURAI_NO_UPDATE_CHECK": "1",
            "PIG_LMSTUDIO_URL": "http://127.0.0.1:9/v1/chat/completions",
            "GIT_CEILING_DIRECTORIES": str(tmp), "PYTHONDONTWRITEBYTECODE": "1", **GIT_ENV,
        }
        for name in ("bin", "agentica_core", "state"):
            shutil.copytree(ROOT / name, self.root / name,
                            ignore=shutil.ignore_patterns("__pycache__", "daemon.pid"))
        (self.root / "agentica_core/licensing.py").write_text(LICENSING_STUB)
        (self.root / "prompts").mkdir()
        shutil.copy2(ROOT / "prompts/meditation_cycle.md", self.root / "prompts")
        (self.root / "state/keep.json").write_text("{}")

    def leave_old_files(self, names=RETIRED) -> None:
        for name in names:
            _script(self.root / name, DAEMON if name == "bin/ronin-daemon.sh" else "# old\n")

    def present(self) -> list[str]:
        return [name for name in RETIRED if (self.root / name).exists()]

    def spawn(self, command: list[str], cwd: Path | None = None, **extra: str) -> subprocess.Popen:
        with (self.obs / "spawned.log").open("a") as log:
            proc = subprocess.Popen(command, env={**self.env, **extra}, stdin=subprocess.DEVNULL,
                                    cwd=cwd or self.tmp, stdout=log, stderr=log, start_new_session=True)
        self.started.append(proc)
        return proc

    def run_daemon(self, via: Path | None = None, **extra: str) -> dict[str, int]:
        """Start the stand-in as `ronin arm` did and record its PID."""
        proc = self.spawn(["bash", str((via or self.root) / "bin/ronin-daemon.sh")], **extra)
        files = {name: self.obs / name for name in ("agent", "grandchild")}
        assert _wait(lambda: all(f.exists() and f.read_text().strip() for f in files.values()))
        self.pid_file.write_text(f"{proc.pid}\n")
        return {"daemon": proc.pid, **{n: int(f.read_text()) for n, f in files.items()}}

    def run_by_hand(self, command: list[str], folder: Path) -> dict[str, int]:
        """Start a daemon as a user typed it, from `folder`. No PID file is written."""
        obs = self.tmp / f"obs-{len(self.started)}"
        obs.mkdir()
        proc = self.spawn(command, cwd=folder, OBS=str(obs))
        files = {name: obs / name for name in ("agent", "grandchild")}
        assert _wait(lambda: all(f.exists() and f.read_text().strip() for f in files.values()))
        return {"daemon": proc.pid, **{n: int(f.read_text()) for n, f in files.items()}}

    def close(self) -> None:
        for proc in self.started:  # each leads its own session
            with suppress(ProcessLookupError, PermissionError):
                os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=10)

    def samurai_install(self, root: Path | None = None) -> subprocess.CompletedProcess:
        done = subprocess.run(
            [sys.executable, str((root or self.root) / "bin/samurai"), "install"], cwd=self.tmp,
            env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=45,
            start_new_session=True)
        done.out = done.stdout + done.stderr
        return done

    def ronin(self, *args: str) -> subprocess.CompletedProcess:
        done = subprocess.run(["bash", str(self.root / "bin/ronin"), *args], cwd=self.tmp,
                              env=self.env, stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=40, start_new_session=True)
        done.out = done.stdout + done.stderr
        return done

    def assert_installed(self, done: subprocess.CompletedProcess) -> None:
        assert done.returncode == 0, done.out
        assert "Traceback" not in done.out, done.out
        settings = json.loads((self.home / ".claude/settings.json").read_text())
        assert any("prompt_injection_guard" in h.get("command", "")
                   for g in settings["hooks"]["PreToolUse"] for h in g["hooks"]), done.out


@pytest.fixture
def make(tmp_path):
    made: list[Older] = []

    def _make(root: str = "my package") -> Older:
        made.append(Older(tmp_path, root))
        return made[-1]

    yield _make
    for product in made:
        product.close()


def _stopped(pids: dict[str, int]) -> None:
    _wait(lambda: not any(map(_alive, pids.values())), 8)
    left = [name for name, pid in pids.items() if _alive(pid)]
    assert not left, f"still running after install: {left}"


# ── D1. nothing retired ships ────────────────────────────────────────────────

@pytest.mark.parametrize("name", RETIRED)
def test_d1_retired_file_does_not_ship(name):
    assert not (ROOT / name).exists()
    tracked = subprocess.run(["git", "ls-files", "--", name], cwd=ROOT, capture_output=True,
                             text=True, check=True, timeout=30).stdout
    assert not tracked


def _runs_retired(relative: str, text: str) -> list[str]:
    """Retired file names in the executable text of one script (comments and docstrings skipped)."""
    names = [Path(n).name for n in RETIRED]
    if relative.endswith(".py") or text.startswith("#!/usr/bin/env python"):
        tree = ast.parse(text)
        docs = {id(node.value) for node in ast.walk(tree)
                if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)}
        lines = [node.value for node in ast.walk(tree)
                 if isinstance(node, ast.Constant) and isinstance(node.value, str)
                 and id(node) not in docs
                 # the installer names the files it deletes; a bare path runs nothing
                 and not (relative == "bin/samurai" and node.value in RETIRED)]
    else:
        lines = [line for line in text.splitlines() if not line.lstrip().startswith(("#", "//", "*", "/*"))]
    return [f"{relative}: {line.strip()[:120]}" for line in lines if any(n in line for n in names)]


def test_d1_scanner_sees_a_script_that_runs_a_retired_file():
    assert _runs_retired("bin/x.sh", 'nohup bash "$BIN_DIR/ronin-daemon.sh" &\n')
    assert _runs_retired("bin/x.py", 'import subprocess\nsubprocess.run(["python3", "bin/reap_stale_doing.py"])\n')
    assert not _runs_retired("bin/x.sh", "# once ran ronin-daemon.sh\n")


def test_d1_no_shipped_script_runs_a_retired_file():
    tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True,
                             check=True, timeout=30).stdout.split("\0")
    found, scanned = [], 0
    for relative in filter(None, tracked):
        path = ROOT / relative
        if relative.startswith(("tests/", "docs/", "dist/")) or not path.is_file():
            continue
        if path.suffix not in (".py", ".sh", ".ts", ".tsx", ".js", ".mjs", ".ps1", ""):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if path.suffix == "" and not text.startswith("#!"):
            continue
        scanned += 1
        found += _runs_retired(relative, text)
    assert scanned > 100
    assert not found, "\n".join(found)


# ── D2. upgrading over an older installation ─────────────────────────────────

def test_d2_install_deletes_every_leftover_file_and_keeps_the_rest(make):
    old = make()
    old.leave_old_files()
    assert old.present() == list(RETIRED)
    old.assert_installed(old.samurai_install())
    assert old.present() == []
    assert [n for n in KEPT if not (old.root / n).exists()] == []


def test_d2_install_succeeds_when_only_some_leftovers_exist(make):
    old = make()
    old.leave_old_files(("bin/dojo_overnight.sh", "prompts/dojo_cycle.md"))
    old.assert_installed(old.samurai_install())
    assert old.present() == []


@pytest.mark.parametrize("root", ["my package", "Order Samurai", "web"])
def test_d2_install_stops_the_daemon_and_everything_it_started(make, root):
    old = make(root)
    old.leave_old_files()
    pids = old.run_daemon()
    assert all(map(_alive, pids.values()))
    done = old.samurai_install()
    old.assert_installed(done)
    _stopped(pids)
    assert not old.pid_file.exists()
    assert CLAIMS_STOP.search(done.out), done.out
    assert old.present() == []


def test_d2_daemon_started_through_a_symlinked_folder_is_stopped(make):
    old = make()
    old.leave_old_files()
    link = old.tmp / "linked package"
    link.symlink_to(old.root, target_is_directory=True)
    pids = old.run_daemon(via=link)
    done = old.samurai_install(root=link)
    old.assert_installed(done)
    _stopped(pids)


def test_d2_agent_that_ignores_sigterm_is_stopped_too(make):
    old = make()
    old.leave_old_files()
    pids = old.run_daemon(STUBBORN="1")
    old.assert_installed(old.samurai_install())
    _stopped(pids)


def test_d2_a_git_repo_in_the_home_folder_is_not_a_checkout_of_the_product(make):
    old = make("web")
    old.leave_old_files()
    subprocess.run(["git", "init", "-q"], cwd=old.home, env={**os.environ, **GIT_ENV}, check=True, timeout=30)
    old.assert_installed(old.samurai_install())
    assert old.present() == []


# How a user might have started it: (command, folder below the product root).
BY_HAND = {
    "./bin/ronin-daemon.sh": (["./bin/ronin-daemon.sh"], "."),
    "bash-bin/ronin-daemon.sh": (["bash", "bin/ronin-daemon.sh"], "."),
    "./ronin-daemon.sh-in-bin": (["./ronin-daemon.sh"], "bin"),
}


@pytest.mark.parametrize("how", BY_HAND)
def test_t1_daemon_started_by_hand_without_a_pid_file_is_stopped(make, how):
    old = make("Order Samurai")
    old.env["PATH"] += ":/usr/sbin"  # where macOS keeps lsof, as in a user's shell
    old.leave_old_files()
    command, folder = BY_HAND[how]
    pids = old.run_by_hand(command, old.root / folder)
    assert not old.pid_file.exists()
    done = old.samurai_install()
    old.assert_installed(done)
    _stopped(pids)
    assert CLAIMS_STOP.search(done.out), done.out


@pytest.mark.parametrize("how", ["relative", "absolute"])
def test_t1_the_same_script_name_run_from_another_folder_is_left_alone(make, how):
    old = make()
    old.env["PATH"] += ":/usr/sbin"
    old.leave_old_files()
    other = old.tmp / "other product"
    _script(other / "bin/ronin-daemon.sh", DAEMON)
    command = ["./bin/ronin-daemon.sh"] if how == "relative" else ["bash", str(other / "bin/ronin-daemon.sh")]
    theirs = old.run_by_hand(command, other)
    ours = old.run_daemon()
    old.assert_installed(old.samurai_install())
    _stopped(ours)
    assert all(map(_alive, theirs.values())), "another folder's daemon was signalled"


def test_t1_a_stale_pid_file_does_not_hide_a_daemon_that_runs(make):
    old = make()
    old.leave_old_files()
    pids = old.run_daemon()
    gone = old.spawn(["/bin/sleep", "0"])
    gone.wait(timeout=10)
    old.pid_file.write_text(f"{gone.pid}\n")
    old.assert_installed(old.samurai_install())
    _stopped(pids)


# ── D3. someone else's PID ───────────────────────────────────────────────────

@pytest.mark.parametrize("program", ["shell-with-a-child", "tail-of-the-daemon-script",
                                     "daemon-of-another-installation"])
def test_d3_pid_of_another_program_is_never_signalled(make, program):
    old = make()
    old.leave_old_files()
    if program == "shell-with-a-child":
        command = ["bash", "-c", "/bin/sleep 60 & wait"]
    elif program == "tail-of-the-daemon-script":
        command = ["/usr/bin/tail", "-f", str(old.root / "bin/ronin-daemon.sh")]
    else:
        other = _script(old.tmp / "other/bin/ronin-daemon.sh", DAEMON)
        command = ["bash", str(other)]
    proc = old.spawn(command)

    def members() -> list[str]:
        table = subprocess.run(["/bin/ps", "-axo", "pgid=,pid=,stat="], capture_output=True,
                               text=True, timeout=10).stdout
        return sorted(r.split()[1] for r in table.splitlines()
                      if r.split()[0] == str(proc.pid) and not r.split()[2].startswith("Z"))

    time.sleep(0.5)
    before = members()
    old.pid_file.write_text(f"{proc.pid}\n")
    done = old.samurai_install()
    old.assert_installed(done)
    time.sleep(0.5)
    assert before and members() == before, f"signalled: {before} -> {members()}"
    assert not CLAIMS_STOP.search(done.out), done.out
    assert old.present() == []


@pytest.mark.parametrize("command", ["disarm", "status"])
def test_d3_ronin_does_not_take_another_program_for_the_daemon(make, command):
    old = make()
    proc = old.spawn(["/bin/sleep", "60"])
    old.pid_file.write_text(f"{proc.pid}\n")
    done = old.ronin(command)
    assert done.returncode == 0, done.out
    assert "RUNNING" not in done.out, done.out
    if command == "disarm":
        assert not CLAIMS_STOP.search(done.out), done.out
    time.sleep(0.3)
    assert proc.poll() is None, "the other program was signalled"


# ── D4. nothing to stop, or no way to tell ───────────────────────────────────

@pytest.mark.parametrize("content", [
    None, b"not-a-pid\n", b"", b"  \n", b"99999999999999999999\n", b"\xff\xfe\x00", "gone",
], ids=["no-file", "words", "empty", "blank", "huge", "binary", "dead-pid"])
def test_d4_install_succeeds_without_a_usable_pid(make, content):
    old = make()
    old.leave_old_files()
    if content == "gone":
        proc = old.spawn(["/bin/sleep", "0"])
        proc.wait(timeout=10)
        content = f"{proc.pid}\n".encode()
    if content is not None:
        old.pid_file.write_bytes(content)
    done = old.samurai_install()
    old.assert_installed(done)
    assert not CLAIMS_STOP.search(done.out), done.out
    assert old.present() == []


@pytest.mark.parametrize("body", ["exit 1", "echo 'ps: broken' >&2; exit 2", "exit 0"],
                         ids=["exit-1", "error", "prints-nothing"])
def test_d4_install_succeeds_when_ps_fails(make, body):
    old = make()
    old.leave_old_files()
    old.run_daemon()
    _script(old.stubs / "ps", f'#!/bin/sh\n: > "$OBS/ps_ran"\n{body}\n')
    done = old.samurai_install()
    assert (old.obs / "ps_ran").exists(), "the failing ps was never called"
    old.assert_installed(done)
    assert not CLAIMS_STOP.search(done.out), done.out


# ── D5. git checkout ─────────────────────────────────────────────────────────

def _checkout(old: Older, top: Path, git_file: bool = False) -> None:
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=top, env={**os.environ, **GIT_ENV}, check=True,
                              capture_output=True, text=True, timeout=60).stdout

    git("init", "-q", *(["--separate-git-dir", str(old.tmp / "gitdir")] if git_file else []))
    git("add", "-A", "-f")
    git("commit", "-q", "-m", "init")
    old.git = git


@pytest.mark.parametrize("layout", ["product-is-the-repo", "dot-git-is-a-file", "product-inside-a-repo"])
def test_d5_checkout_keeps_tracked_files_and_still_stops_the_daemon(make, layout):
    nested = layout == "product-inside-a-repo"
    old = make("mono/Governance/Order Samurai" if nested else "my package")
    old.leave_old_files()
    _checkout(old, old.tmp / "mono" if nested else old.root, git_file=layout == "dot-git-is-a-file")
    pids = old.run_daemon()  # after the commit, so daemon.pid is untracked
    done = old.samurai_install()
    old.assert_installed(done)
    _stopped(pids)
    deleted = [line for line in old.git("status", "--porcelain").splitlines() if "D" in line[:2]]
    assert not deleted, "install deleted tracked files:\n" + "\n".join(deleted)
    assert old.present() == list(RETIRED)


# ── D6. ronin arm ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("tier", ["free", "pro"])
@pytest.mark.parametrize("earlier_pid", [None, "424242\n"], ids=["no-pid-file", "stale-pid-file"])
def test_d6_arm_says_the_daemon_was_removed_and_starts_nothing(make, tier, earlier_pid):
    old = make()
    _script(old.root / "bin/ronin-daemon.sh", '#!/usr/bin/env bash\n: > "$OBS/daemon_started"\n')
    if tier == "pro":
        (old.home / ".samurai").mkdir()
        (old.home / ".samurai/license.json").write_text('{"tier": "pro"}')
    if earlier_pid:
        old.pid_file.write_text(earlier_pid)
    done = old.ronin("arm")
    assert done.returncode != 0, done.out
    assert re.search(r"(?i)daemon\b.*\bremoved", done.out), done.out
    assert "armed" not in done.out.lower(), done.out
    assert not _wait(lambda: (old.obs / "daemon_started").exists(), 1.5), "arm started the old script"
    assert (old.pid_file.read_text() if old.pid_file.exists() else None) == earlier_pid


# ── D7. what stays ───────────────────────────────────────────────────────────

def test_d7_disarm_stops_a_daemon_left_by_an_earlier_version(make):
    old = make()
    old.leave_old_files()
    pids = old.run_daemon()
    done = old.ronin("disarm")
    assert done.returncode == 0, done.out
    assert _wait(lambda: not _alive(pids["daemon"])), done.out


def test_d7_disarm_with_nothing_running_succeeds(make):
    old = make()
    done = old.ronin("disarm")
    assert done.returncode == 0, done.out


@pytest.mark.parametrize("state", ["daemon-running", "nothing-running", "flag-left-by-old-disarm"])
def test_t2_disarm_leaves_no_stop_flag_and_ronin_pillar_is_not_blocked(make, state):
    old = make()
    stop = old.root / "state/MEDITATION_STOP"
    if state == "daemon-running":
        old.leave_old_files()
        old.run_daemon()
    if state == "flag-left-by-old-disarm":
        stop.touch()
    done = old.ronin("disarm")
    assert done.returncode == 0, done.out
    assert not stop.exists()
    pillar = subprocess.run(["bash", str(old.root / "bin/ronin-pillar"), "bow"], cwd=old.root, env=old.env,
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=40,
                            start_new_session=True)
    assert "MEDITATION_STOP" not in pillar.stdout + pillar.stderr, pillar.stderr


def test_d7_disarm_stops_a_daemon_started_by_hand(make):
    old = make()
    old.leave_old_files()
    pids = old.run_by_hand(["./bin/ronin-daemon.sh"], old.root)
    done = old.ronin("disarm")
    assert done.returncode == 0, done.out
    assert _wait(lambda: not _alive(pids["daemon"]), 3), done.out


def test_d7_status_reports_a_running_and_then_a_dead_daemon(make):
    old = make()
    old.leave_old_files()
    pids = old.run_daemon()
    done = old.ronin("status")
    assert done.returncode == 0 and f"RUNNING (PID {pids['daemon']})" in done.out, done.out
    old.close()
    done = old.ronin("status")
    assert done.returncode == 0 and "STOPPED" in done.out, done.out


def test_d7_propose_prints_the_proposed_backlog(make):
    old = make()
    (old.root / "state/PROPOSED_BACKLOG.json").write_text('{"items": [{"id": "AUTO-77"}]}')
    done = old.ronin("propose")
    assert done.returncode == 0 and "AUTO-77" in done.out, done.out


@pytest.mark.parametrize("arg, approved", [("H-1", {"H-1"}), ("--all", {"Q-1"}), ("", set())],
                         ids=["by-id", "all-queue-tier", "list-only"])
def test_d7_approve_hitl_approves_only_what_was_asked(make, arg, approved):
    old = make()
    queue = old.root / "state/hitl_queue.json"
    queue.write_text(json.dumps({"items": [
        {"id": i, "status": "pending", "tier_assigned": t, "skill": "demo"}
        for i, t in (("H-1", "hitl"), ("Q-1", "queue"))]}))
    done = old.ronin("approve-hitl", *([arg] if arg else []))
    assert done.returncode == 0, done.out
    items = json.loads(queue.read_text())["items"]
    assert {i["id"] for i in items if i["status"] == "approved"} == approved


# ── D8. no promises ──────────────────────────────────────────────────────────

PROMISE = re.compile(
    r"(?i)nightly\s+dojo|dojo\s+(?:history|run|regression)|ronin[\w\s*`-]{0,20}daemon|\bronin\s+arm\b|"
    + "|".join(re.escape(Path(n).name) for n in RETIRED))
CUSTOMER_TEXT = ("README.md", "TERMS.md", "EULA.md", "docs/ONBOARDING.md", "AGENTS.md",
                 "dashboard-ui/src/components/LandingPage.tsx")


def _promises(text: str) -> list[str]:
    return [s.strip()[:160] for s in re.split(r"(?<=[.!?])\s+|\n\s*\n|\n(?=\s*[-*|#<{])", text)
            if PROMISE.search(s) and not re.search(r"(?i)removed|no longer|retired", s)]


def test_d8_promise_detector_fires_on_the_old_wording():
    assert _promises("- Ronin background daemon")
    assert _promises("Pro adds the Nightly\nDojo.")
    assert not _promises("The Ronin daemon was removed.")


@pytest.mark.parametrize("name", CUSTOMER_TEXT)
def test_d8_customer_text_does_not_promise_the_dojo_or_daemon(name):
    assert _promises((ROOT / name).read_text(encoding="utf-8")) == []


SELLS_CHECKS = re.compile(
    r"(?i)\b(?:scheduled|background|nightly|overnight|unattended|24/7)(?![\w-])[\w \t-]{0,30}?"
    r"\b(?:checks?|scans?|audits?|daemons?|monitoring|regressions?|remediation|repairs?)\b")


def _sells_checks(text: str) -> list[str]:
    return [s.strip()[:160] for s in re.split(r"(?<=[.!?])\s+|\n\s*\n|\n(?=\s*[-*|#<{])", text)
            if SELLS_CHECKS.search(s)
            and not re.search(r"(?i)\b(?:not|no|never|without|removed|retired|excludes)\b", s)]


def test_t7_detector_fires_on_the_old_wording():
    assert _sells_checks("Upgrade to Pro for deeper diagnostics, scheduled checks, and review.")
    assert _sells_checks("**Pro** adds scheduled\nchecks.") or _sells_checks("**Pro** adds scheduled checks.")
    assert not _sells_checks("A license does not authorize unattended LLM-generated repair.")


@pytest.mark.parametrize("name", (*CUSTOMER_TEXT, "dashboard-ui/src/App.tsx"))
def test_t7_no_shipped_text_sells_scheduled_or_background_checks(name):
    assert _sells_checks((ROOT / name).read_text(encoding="utf-8")) == []


def test_d8_pro_features_do_not_list_the_dojo_or_daemon():
    tree = ast.parse((ROOT / "agentica_core/licensing.py").read_text(encoding="utf-8"))
    features = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                    and any(getattr(t, "id", "") == "PRO_FEATURES" for t in n.targets))
    assert features
    assert [f for f in features if re.search(r"(?i)dojo|daemon", f)] == []
