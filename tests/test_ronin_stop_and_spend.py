"""Acceptance tests: stopping the Ronin daemon, what an interrupted cycle costs, and `ronin arm`.

R1. The dirty-tree refusal gives a stash command that keeps the budget ledger.
R2. `ronin disarm` during a cycle stops the agent and its child, books the cycle and exits.
R3. A cycle stopped by its time limit is booked at its whole allowance unless its last
    line reports the cost.
R4. `ronin arm` does not report success for a daemon that dies 3 s after its baseline.

The real bin/ronin and bin/ronin-daemon.sh run on a copy in a throwaway git repo, with a
temporary HOME and a stub `claude`. Nothing opens a socket.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from contextlib import suppress
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LEDGER = "state/budget_ledger.json"
ALLOWANCE = 1.5  # $2.00 limit, $0.50 already spent
SPENT_BEFORE = 0.5
FALLBACK = 0.17  # CYCLE_COST_USD
REAL_TIMEOUT = shutil.which("timeout") or shutil.which("gtimeout")

GIT_ENV = {
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.test",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.test",
}

ASSISTANT = '{"type": "assistant"}\n'
RESULT = '{"type": "result", "result": "done", "total_cost_usd": 0.3}\n'
NO_COST = ASSISTANT
FINAL_COST = ASSISTANT + RESULT + "\n\n"  # the last NON-EMPTY line carries the cost
COST_THEN_MORE = ASSISTANT + RESULT + ASSISTANT

# Plays the plan in $OBS/plan.json once. Everything it starts ends by itself within 60 s.
AGENT = """import json, os, signal, subprocess, sys, time
from pathlib import Path
obs = Path(os.environ["OBS"])
plan = json.loads((obs / "plan.json").read_text())
if plan["ignore_term"]:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)  # the child inherits this
with (obs / "agent_calls").open("a") as out:
    out.write(json.dumps(sys.argv[1:]) + "\\n")
if plan["edit"]:
    with open("notes.txt", "a") as out:
        out.write("edited by the cycle\\n")
    Path("new_by_cycle.txt").write_text("new\\n")
if plan["stop"]:
    Path("state/MEDITATION_STOP").touch()
child = None
if plan["hang"]:
    child = subprocess.Popen(["/bin/sleep", "60"], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).pid
sys.stdout.write(plan["output"])
sys.stdout.flush()
(obs / "agent.tmp").write_text(json.dumps({"pid": os.getpid(), "child": child}))
(obs / "agent.tmp").replace(obs / "agent.json")
if plan["hang"]:
    time.sleep(60)
"""


def _script(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)
    return path


def _ps() -> dict[int, tuple[int, str]]:
    """{pid: (ppid, command)} of every process that is not a zombie."""
    out = subprocess.run(["ps", "-ax", "-ww", "-o", "pid=,ppid=,stat=,command="],
                         capture_output=True, text=True, timeout=10).stdout
    found = {}
    for line in out.splitlines():
        parts = line.split(None, 3)
        if len(parts) == 4 and not parts[2].startswith("Z"):
            found[int(parts[0])] = (int(parts[1]), parts[3])
    return found


def _tree(pid: int) -> set[int]:
    table, found = _ps(), {pid}
    while True:
        more = {p for p, (parent, _) in table.items() if parent in found} - found
        if not more:
            return found
        found |= more


def _kill(pids) -> None:
    for pid in pids:
        if pid:
            with suppress(ProcessLookupError, PermissionError):
                os.kill(pid, signal.SIGKILL)


def _wait(condition, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    return True


def _timeout_free_path(tools: Path) -> str:
    """The system directories, with no `timeout` program reachable."""
    if not shutil.which("timeout", path="/usr/bin:/bin"):
        return "/usr/bin:/bin"
    farm = tools / "farm"  # Linux: link everything except timeout
    farm.mkdir(parents=True)
    for folder in ("/usr/bin", "/bin"):
        for entry in os.scandir(folder):
            link = farm / entry.name
            if entry.name != "timeout" and not os.path.lexists(link):
                link.symlink_to(entry.path)
    return str(farm)


class Rig:
    def __init__(self, tmp: Path, with_timeout: bool = False, cycle_timeout: str = "600"):
        self.tmp, self.obs, self.repo = tmp, tmp / "obs", tmp / "repo"
        self.obs.mkdir(parents=True)
        home, stubs = tmp / "home", tmp / "stubs"
        home.mkdir()
        for name in ("ronin", "ronin-daemon.sh"):
            _script(self.repo / "bin" / name, (ROOT / "bin" / name).read_text("utf-8"))
        _script(self.repo / "bin/lib_pro_gate.sh",
                "require_pro() { return 0; }\nis_pro() { return 0; }\n")
        _script(self.repo / "prompts/meditation_cycle.md", "stub prompt\n")
        _script(self.repo / "state/MEDITATION_STATE.json",
                json.dumps({"backlog": [{"id": "b1", "status": "approved"}]}))
        (self.repo / "notes.txt").write_text("original\n")
        self.ledger_path = self.repo / LEDGER
        self.ledger_path.write_text(json.dumps(
            {"date": date.today().isoformat(), "spent_usd": SPENT_BEFORE,
             "daily_limit_usd": 2.0, "cycles": 1}))
        _script(stubs / "claude", f"#!{sys.executable}\n{AGENT}")
        _script(stubs / "python3", f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
        _script(stubs / "curl", "#!/bin/sh\nexit 1\n")
        # Skip only the daemon's 30 s back-off after a failed cycle.
        _script(stubs / "sleep", '#!/bin/sh\n[ "$1" = 30 ] && exit 0\nexec /bin/sleep "$@"\n')
        if with_timeout:
            (stubs / "timeout").symlink_to(REAL_TIMEOUT)
            system = "/usr/bin:/bin"
        else:
            system = _timeout_free_path(tmp / "tools")
        validator = _script(tmp / "validate.sh", "echo 'Summary: checked'\n")
        self.env = {
            "HOME": str(home), "SAMURAI_HOME": str(home / ".samurai"), "TMPDIR": str(tmp),
            "PATH": f"{stubs}:{system}", "OBS": str(self.obs), "REPO_DIR": str(self.repo),
            "DAILY_BUDGET_USD": "2.00", "CYCLE_COST_USD": str(FALLBACK), "COOLDOWN": "0",
            "CYCLE_TIMEOUT": cycle_timeout, "VALIDATE_CMD": f"sh {validator}",
            "PYTHONDONTWRITEBYTECODE": "1", **GIT_ENV,
        }
        for args in (("init", "-q"), ("add", "-A"), ("commit", "-q", "-m", "init")):
            self.git(*args)
        self.plan()

    def git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.repo, env=self.env, check=True,
                              capture_output=True, text=True, timeout=30).stdout

    def plan(self, output: str = NO_COST, hang: bool = False, ignore_term: bool = False,
             edit: bool = False, stop: bool = True) -> "Rig":
        (self.obs / "plan.json").write_text(json.dumps(
            {"output": output, "hang": hang, "ignore_term": ignore_term, "edit": edit,
             "stop": stop}))
        (self.obs / "agent.json").unlink(missing_ok=True)
        return self

    def start(self, argv: list[str], log: str) -> subprocess.Popen:
        with (self.obs / log).open("w") as out:
            return subprocess.Popen(argv, cwd=self.repo, env=self.env, stdin=subprocess.DEVNULL,
                                    stdout=out, stderr=out, start_new_session=True)

    def start_daemon(self) -> subprocess.Popen:
        (self.repo / "state/MEDITATION_STOP").unlink(missing_ok=True)
        return self.start(["bash", str(self.repo / "bin/ronin-daemon.sh")], "daemon.log")

    def finish(self, proc: subprocess.Popen, seconds: float = 40) -> str:
        """Wait for the daemon; kill its group if it does not end. Returns its output."""
        try:
            proc.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            pass
        finally:
            self.reap(proc)
        return (self.obs / "daemon.log").read_text("utf-8")

    def reap(self, proc: subprocess.Popen) -> None:
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(timeout=10)
        _kill(self.agent.values())

    @property
    def agent(self) -> dict:
        path = self.obs / "agent.json"
        return json.loads(path.read_text()) if path.exists() else {}

    @property
    def agent_calls(self) -> list[list[str]]:
        path = self.obs / "agent_calls"
        return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []

    @property
    def ledger(self) -> dict:
        return json.loads(self.ledger_path.read_text())

    @property
    def logbook(self) -> str:
        path = self.repo / "artifacts/ronin_logs.md"
        return path.read_text("utf-8") if path.exists() else ""

    def allowance(self) -> float:
        args = self.agent_calls[0]
        return float(args[args.index("--max-budget-usd") + 1])


def _timeout_params():
    skip = pytest.mark.skipif(REAL_TIMEOUT is None, reason="no real `timeout` program on this host")
    return [pytest.param(True, id="with-timeout", marks=skip), pytest.param(False, id="no-timeout")]


# ── R1. the refusal's stash command ──────────────────────────────────────────

@pytest.mark.parametrize("staged", [False, True], ids=["unstaged", "staged"])
def test_r1_stash_command_in_the_refusal_keeps_the_ledger(tmp_path, staged):
    rig = Rig(tmp_path / "r")
    rig.plan(output=RESULT, edit=True)
    rig.finish(rig.start_daemon())
    assert rig.ledger["spent_usd"] == pytest.approx(SPENT_BEFORE + 0.3)
    (rig.repo / "new_by_cycle.txt").unlink()
    if staged:
        rig.git("add", "notes.txt", LEDGER)
    spent = rig.ledger_path.read_bytes()

    rig.plan()
    refusal = rig.finish(rig.start_daemon())
    assert len(rig.agent_calls) == 1, f"the daemon did not refuse a dirty tree\n{refusal}"
    found = re.search(r"\bgit\b[^`\n]*?\bstash\b[^`\n]*", refusal)
    assert found, f"the refusal gives no stash command:\n{refusal}"
    command = re.sub(r"(?<=[^ /.])\.$", "", found[0].rstrip())  # a sentence's full stop

    done = subprocess.run(["/bin/bash", "-c", command], cwd=rig.repo, env=rig.env,
                          capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, f"{command!r} failed: {done.stderr}"
    assert rig.ledger_path.read_bytes() == spent, f"{command!r} changed the ledger"
    assert (rig.repo / "notes.txt").read_text() == "original\n", f"{command!r} left the edit"
    rig.plan()
    out = rig.finish(rig.start_daemon())
    assert len(rig.agent_calls) == 2, f"still refused after {command!r}\n{out}"


# ── R2. disarm during a cycle ────────────────────────────────────────────────

# id: (agent plan, what the ledger should read afterwards)
DISARM_CASES = {
    "no-cost-line": ({"output": NO_COST}, SPENT_BEFORE + ALLOWANCE),
    "cost-on-last-line": ({"output": FINAL_COST}, SPENT_BEFORE + 0.3),
    "cost-then-more-output": ({"output": COST_THEN_MORE}, SPENT_BEFORE + ALLOWANCE),
    "agent-ignores-sigterm": ({"output": NO_COST, "ignore_term": True}, SPENT_BEFORE + ALLOWANCE),
}
DISARM_PARAMS = [
    pytest.param((timed, name), id=f"{'with' if timed else 'no'}-timeout-{name}",
                 marks=[] if (REAL_TIMEOUT or not timed)
                 else pytest.mark.skip(reason="no real `timeout` program"))
    for timed in (True, False) for name in DISARM_CASES
]


@pytest.fixture(scope="module")
def disarmed(tmp_path_factory):
    """Arm every scenario, disarm each during its cycle, and give all of them one shared
    15 s to wind down. Returns what each looked like then."""
    runs, results = {}, {}
    try:
        index = 0
        for timed in (True, False):
            if timed and not REAL_TIMEOUT:
                continue
            for name, (plan, _) in DISARM_CASES.items():
                index += 1
                # A time limit no other process uses, so its watchdog can be found by name.
                marker = str(700000 + (os.getpid() % 1000) * 10 + index)
                rig = Rig(tmp_path_factory.mktemp("disarm") / "r", timed, cycle_timeout=marker)
                rig.plan(hang=True, edit=True, stop=False, **plan)
                arm = rig.start(["bash", str(rig.repo / "bin/ronin"), "arm"], "arm.log")
                runs[(timed, name)] = {"rig": rig, "arm": arm, "marker": marker, "pids": set()}
        for run in runs.values():
            rig = run["rig"]
            run["armed"] = run["arm"].wait(timeout=40)
            assert _wait(lambda: rig.agent, 20), (rig.obs / "arm.log").read_text()
            pid_file = rig.repo / "state/daemon.pid"
            assert pid_file.exists(), (rig.obs / "arm.log").read_text()
            run["daemon"] = int(pid_file.read_text())
            run["pids"] = _tree(run["daemon"])
            assert {rig.agent["pid"], rig.agent["child"]} <= run["pids"]
        for run in runs.values():
            rig = run["rig"]
            subprocess.run(["bash", str(rig.repo / "bin/ronin"), "disarm"], cwd=rig.repo,
                           env=rig.env, capture_output=True, timeout=30, check=True)
        deadline = time.monotonic() + 15

        def left(run, table):
            watchdog = re.compile(rf"\b(sleep|timeout) {run['marker']}s?\b")
            return (run["pids"] & set(table)) | {p for p, (_, c) in table.items() if watchdog.search(c)}

        while True:
            table = _ps()
            if not any(left(r, table) for r in runs.values()) or time.monotonic() > deadline:
                break
            time.sleep(0.2)
        for key, run in runs.items():
            rig, alive = run["rig"], left(run, table)
            run["pids"] |= alive
            results[key] = {
                "daemon_alive": run["daemon"] in table,
                "agent_alive": rig.agent["pid"] in table,
                "child_alive": rig.agent["child"] in table,
                "left": sorted(table[p][1][:120] for p in alive),
                "ledger": rig.ledger,
                "allowance": rig.allowance(),
                "notes": (rig.repo / "notes.txt").read_text(),
                "new_file": (rig.repo / "new_by_cycle.txt").exists(),
                "logbook": rig.logbook,
            }
    finally:
        for run in runs.values():
            _kill(run["pids"])
            _kill(run["rig"].agent.values())
            with suppress(ProcessLookupError, PermissionError):
                os.killpg(run["arm"].pid, signal.SIGKILL)
    return results


@pytest.mark.parametrize("key", DISARM_PARAMS)
def test_r2_disarm_stops_the_agent_within_15s(disarmed, key):
    assert not disarmed[key]["agent_alive"], disarmed[key]["left"]


@pytest.mark.parametrize("key", DISARM_PARAMS)
def test_r2_disarm_stops_the_child_the_agent_started(disarmed, key):
    assert not disarmed[key]["child_alive"], disarmed[key]["left"]


@pytest.mark.parametrize("key", DISARM_PARAMS)
def test_r2_disarm_ends_the_daemon(disarmed, key):
    assert not disarmed[key]["daemon_alive"], disarmed[key]["left"]


@pytest.mark.parametrize("key", DISARM_PARAMS)
def test_r2_disarm_leaves_no_watchdog_or_other_process(disarmed, key):
    assert disarmed[key]["left"] == []


@pytest.mark.parametrize("key", DISARM_PARAMS)
def test_r2_disarm_books_one_cycle_at_the_right_cost(disarmed, key):
    seen = disarmed[key]
    assert seen["allowance"] == pytest.approx(ALLOWANCE)
    assert seen["ledger"]["cycles"] == 2, f"ledger: {seen['ledger']}\n{seen['logbook']}"
    assert seen["ledger"]["spent_usd"] == pytest.approx(DISARM_CASES[key[1]][1])


@pytest.mark.parametrize("key", DISARM_PARAMS)
def test_r2_disarm_leaves_the_interrupted_cycles_edits_in_place(disarmed, key):
    assert (disarmed[key]["notes"], disarmed[key]["new_file"]) == (
        "original\nedited by the cycle\n", True)


# ── R3. the time limit ───────────────────────────────────────────────────────

LIMIT_CASES = {
    "no-cost-line": (NO_COST, SPENT_BEFORE + ALLOWANCE),
    "cost-then-more-output": (COST_THEN_MORE, SPENT_BEFORE + ALLOWANCE),
    "cost-on-last-line": (FINAL_COST, SPENT_BEFORE + 0.3),
}
LIMIT_PARAMS = [
    pytest.param((timed, name), id=f"{'with' if timed else 'no'}-timeout-{name}",
                 marks=[] if (REAL_TIMEOUT or not timed)
                 else pytest.mark.skip(reason="no real `timeout` program"))
    for timed in (True, False) for name in LIMIT_CASES
]


@pytest.fixture(scope="module")
def timed_out(tmp_path_factory):
    """Each scenario runs one cycle into a 4 s time limit; they run side by side."""
    runs, results = {}, {}
    try:
        for timed in (True, False):
            if timed and not REAL_TIMEOUT:
                continue
            for name, (output, _) in LIMIT_CASES.items():
                rig = Rig(tmp_path_factory.mktemp("limit") / "r", timed, cycle_timeout="4")
                rig.plan(output=output, hang=True)
                runs[(timed, name)] = (rig, rig.start_daemon())
        for key, (rig, proc) in runs.items():
            out = rig.finish(proc, 30)
            results[key] = {"ledger": rig.ledger, "logbook": rig.logbook, "out": out,
                            "started": bool(rig.agent_calls)}
    finally:
        for rig, proc in runs.values():
            rig.reap(proc)
    return results


@pytest.mark.parametrize("key", LIMIT_PARAMS)
def test_r3_timed_out_cycle_is_booked_correctly(timed_out, key):
    seen = timed_out[key]
    assert seen["started"], seen["out"]
    assert seen["ledger"]["cycles"] == 2, seen["out"]
    assert seen["ledger"]["spent_usd"] == pytest.approx(LIMIT_CASES[key[1]][1]), seen["out"]


@pytest.mark.parametrize("key", LIMIT_PARAMS)
def test_r3_timed_out_cycle_is_logged_as_timeout(timed_out, key):
    assert "TIMEOUT" in timed_out[key]["logbook"], timed_out[key]["logbook"]


@pytest.mark.parametrize("with_timeout", _timeout_params())
@pytest.mark.parametrize("output, cost", [
    pytest.param(COST_THEN_MORE, 0.3, id="cost-then-more-output"),
    pytest.param(NO_COST, FALLBACK, id="no-cost-line"),
])
def test_r3_cycle_that_finishes_normally_is_booked_as_before(tmp_path, with_timeout, output, cost):
    rig = Rig(tmp_path / "r", with_timeout)
    rig.plan(output=output)
    out = rig.finish(rig.start_daemon(), 30)
    assert rig.ledger["spent_usd"] == pytest.approx(SPENT_BEFORE + cost), out
    assert "TIMEOUT" not in rig.logbook


# ── R4. ronin arm ────────────────────────────────────────────────────────────

def _arm(rig: Rig):
    proc = rig.start(["bash", str(rig.repo / "bin/ronin"), "arm"], "arm.log")
    try:
        rc = proc.wait(timeout=45)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        raise
    return proc, rc, (rig.obs / "arm.log").read_text("utf-8")


@pytest.mark.parametrize("code", [0, 1], ids=["exit-0", "exit-1"])
def test_r4_arm_reports_a_daemon_that_dies_3s_after_its_baseline(tmp_path, code):
    rig = Rig(tmp_path / "r")
    _script(rig.repo / "bin/ronin-daemon.sh",
            "#!/usr/bin/env bash\n"
            'echo "2026-01-01 00:00:00 | Initial WARN baseline: 3"\n'
            f"/bin/sleep 3\necho gave-up-after-baseline\nexit {code}\n")
    proc, rc, out = _arm(rig)
    try:
        assert not ("Daemon armed" in out and rc == 0), out
        assert rc != 0, out
        assert "gave-up-after-baseline" in out, out
        assert not (rig.repo / "state/daemon.pid").exists(), "stale state/daemon.pid left behind"
    finally:
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)


def test_r4_arm_reports_a_daemon_that_reaches_its_first_cycle(tmp_path):
    rig = Rig(tmp_path / "r")
    rig.plan(hang=True, stop=False)
    proc, rc, out = _arm(rig)
    pids = set()
    try:
        assert rc == 0, out
        shown = re.search(r"Daemon armed \(PID (\d+)\)", out)
        assert shown, out
        assert shown[1] == (rig.repo / "state/daemon.pid").read_text().strip()
        assert _wait(lambda: rig.agent, 20), "the daemon never reached its first cycle"
        pids = _tree(int(shown[1]))
        assert rig.agent["pid"] in pids
    finally:
        _kill(pids)
        _kill(rig.agent.values())
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
