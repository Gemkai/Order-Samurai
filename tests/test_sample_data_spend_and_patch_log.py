"""Installer sample data, Ronin daemon spend accounting, and the patch review log.

Every script under test runs as a subprocess on a copy in tmp_path, with a temporary
HOME, stub commands on PATH and file:// downloads. Nothing here opens a socket.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import zipfile
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentica_core import chain_ledger  # noqa: E402

GIT_ENV = {
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.test",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.test",
}


def _env(tmp_path: Path, *path_first: Path, **extra: str) -> dict[str, str]:
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    path = [*map(str, path_first), str(Path(sys.executable).parent), "/usr/bin", "/bin"]
    return {
        "HOME": str(home), "SAMURAI_HOME": str(home / ".samurai"), "TMPDIR": str(tmp_path),
        "PATH": ":".join(path), "PYTHONDONTWRITEBYTECODE": "1", **GIT_ENV, **extra,
    }


def _script(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)
    return path


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, env={**os.environ, **GIT_ENV}, check=True,
                          capture_output=True, text=True, timeout=30).stdout


def _commit_all(repo: Path) -> None:
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")


# ── A. install.sh ─────────────────────────────────────────────────────────────

PAYLOAD = "dashboard-ui/public/wid_payload.json"
SAMPLE = b'{"who": "shipped sample"}\n'
# Only a payload built on the user's machine has a top-level "license" object.
USER = b'{"who": "existing user", "license": {"tier": "free"}}\n'
KEY = "FAKE-TEST-KEY-0000"

# Records each call, and the payload that is live at the moment `samurai install` runs.
CLI = """import os, shutil, sys
from pathlib import Path
obs = Path(os.environ["OBS"])
with (obs / "calls").open("a") as out:
    out.write(sys.argv[1] + "\\n")
live = Path(__file__).resolve().parents[1] / "dashboard-ui/public/wid_payload.json"
if sys.argv[1] == "install":
    (obs / "install_key").write_text(os.environ.get("SAMURAI_LICENSE_KEY", "unset"))
    if live.exists():
        shutil.copyfile(live, obs / "payload_at_install")
"""
# move does what the package's own script does to the live payload, move-fail then fails,
# rebuild then writes a new one; noop leaves it; fail exits before touching it.
CHILD = """#!/usr/bin/env bash
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
echo bin/install.sh >> "$OBS/calls"
cat > "$OBS/child_stdin"
printf %s "${SAMURAI_LICENSE_KEY-unset}" > "$OBS/child_key"
LIVE="$HERE/dashboard-ui/public/wid_payload.json"
case "$CHILD" in
  move*|rebuild) if [ ! -e "$HERE/.git" ] && [ -f "$LIVE" ]; then
          mv -f "$LIVE" "$HERE/dashboard-ui/public/wid_payload.demo.json"
        fi ;;
esac
case "$CHILD" in
  rebuild) echo '{"who": "rebuilt", "license": {}}' > "$LIVE" ;;
  *fail) exit 3 ;;
esac
"""


class Installer:
    """One package, installed through either branch of the real install.sh."""

    def __init__(self, tmp_path: Path, branch: str):
        self.tmp, self.branch = tmp_path, branch
        self.obs = tmp_path / "obs"
        self.obs.mkdir()
        self.home = tmp_path / "Buyer Home"
        self.home.mkdir()
        self.root = self.home / ".samurai/core" if branch == "web" else tmp_path / "my package"
        self.payload = self.root / PAYLOAD
        self.files = {"bin/samurai": CLI.encode(), "bin/install.sh": CHILD.encode(), PAYLOAD: SAMPLE}

    def set_live_payload(self, data: bytes) -> None:
        """What an earlier install left in the live path."""
        if self.branch == "web":
            self.payload.parent.mkdir(parents=True)
            self.payload.write_bytes(data)
        else:
            self.files[PAYLOAD] = data

    def run(self, child: str = "move", stdin: bytes = b"", before=lambda: None, **extra: str):
        env = _env(self.tmp, OBS=str(self.obs), CHILD=child, SAMURAI_NO_PROMPT="1",
                   SAMURAI_NO_UPDATE_CHECK="1", OS_SHA_RETRY_DELAY="0", **extra)
        env.update(HOME=str(self.home), SAMURAI_HOME=str(self.home / ".samurai"))
        script = (ROOT / "install.sh").read_bytes()
        cwd = self.tmp / "elsewhere"
        cwd.mkdir()
        if self.branch == "web":
            site = self.tmp / "site"
            site.mkdir()
            archive = site / "order-samurai-core.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                for name, data in self.files.items():
                    info = zipfile.ZipInfo(name)
                    info.external_attr = 0o100755 << 16
                    zf.writestr(info, data)
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            (site / f"{archive.name}.sha256").write_text(f"{digest}  {archive.name}\n")
            env["OS_CORE_BASE_URL"] = site.as_uri()
            command, stdin = ["/bin/bash"], script  # curl | bash
        else:
            for name, data in self.files.items():
                _script(self.root / name, data.decode())
            _script(self.root / "install.sh", script.decode())
            command = ["/bin/bash", str(self.root / "install.sh")]
        before()
        done = subprocess.run(command, cwd=cwd, env=env, input=stdin, capture_output=True, timeout=60)
        self.output = (done.stdout + done.stderr).decode("utf-8", errors="replace")
        assert done.returncode == 0, self.output
        assert "installed and verified successfully" in self.output, self.output
        return self

    @property
    def calls(self) -> list[str]:
        return (self.obs / "calls").read_text().splitlines()


@pytest.fixture(params=["unpacked", "web"])
def installer(request, tmp_path):
    return Installer(tmp_path, request.param)


@pytest.fixture
def web(tmp_path):
    return Installer(tmp_path, "web")


def test_samurai_install_runs_before_the_package_installer(installer):
    assert installer.run().calls == ["install", "bin/install.sh", "doctor"]


def test_sample_payload_is_not_live_after_install(installer):
    installer.run()
    assert not installer.payload.exists() or installer.payload.read_bytes() != SAMPLE


def test_failing_package_installer_is_reported_in_one_line_and_install_continues(installer):
    installer.run("fail")
    assert installer.calls == ["install", "bin/install.sh", "doctor"]
    notes = [line for line in installer.output.lower().splitlines()
             if "dependenc" in line and "not installed" in line and "protection" in line]
    assert len(notes) == 1, installer.output


def test_package_without_its_own_installer_still_installs(installer):
    del installer.files["bin/install.sh"]
    assert installer.run().calls == ["install", "doctor"]


@pytest.mark.parametrize("child", ["noop", "fail"])
def test_web_upgrade_keeps_the_users_existing_payload(web, child):
    web.set_live_payload(USER)
    web.run(child)
    assert (web.obs / "payload_at_install").read_bytes() == USER
    assert web.payload.read_bytes() == USER


def test_package_installer_does_not_read_the_parents_stdin(installer):
    installer.run(stdin=b"parent stdin\n")
    seen = installer.obs / "child_stdin"
    assert seen.exists(), f"bin/install.sh never ran: {installer.calls}"
    assert seen.read_bytes() == b""


def test_licence_key_reaches_samurai_install_but_not_the_package_installer(installer):
    installer.run(SAMURAI_LICENSE_KEY=KEY)
    seen = [(installer.obs / name).read_text() for name in ("child_key", "install_key")]
    assert seen == ["unset", KEY]


@pytest.mark.parametrize("child", ["move", "move-fail"])
def test_real_payload_is_put_back_when_no_new_one_is_written(installer, child):
    installer.set_live_payload(USER)
    installer.run(child)
    assert installer.payload.exists(), "the user's dashboard data is gone from the live path"
    assert installer.payload.read_bytes() == USER


@pytest.mark.parametrize("sample", [
    pytest.param(SAMPLE, id="this-release"),
    pytest.param(b'{"who": "sample of an earlier release"}\n', id="earlier-release"),
    pytest.param(b'{"pillars": {"license": {"tier": "free"}}}\n', id="nested-license-only"),
])
@pytest.mark.parametrize("child", ["move", "move-fail"])
def test_sample_payload_is_never_put_back(installer, child, sample):
    installer.set_live_payload(sample)
    installer.run(child)
    assert not installer.payload.exists(), installer.payload.read_bytes()


def test_rebuilt_payload_is_not_replaced_by_the_earlier_one(installer):
    installer.set_live_payload(USER)
    installer.run("rebuild")
    assert json.loads(installer.payload.read_text())["who"] == "rebuilt"


@pytest.mark.parametrize("git_entry", ["directory", "file"])
def test_git_checkout_keeps_its_tracked_payload(tmp_path, git_entry):
    checkout = Installer(tmp_path, "unpacked")

    def make_checkout():
        if git_entry == "directory":
            (checkout.root / ".git").mkdir()
        else:  # linked worktree
            (checkout.root / ".git").write_text("gitdir: /nonexistent\n")

    checkout.run(before=make_checkout)
    assert checkout.payload.read_bytes() == SAMPLE


# ── B. bin/ronin-daemon.sh spend ──────────────────────────────────────────────

FALLBACK = 0.17  # CYCLE_COST_USD; differs from the script's default and every reported cost
# Plays one planned cycle per call, then raises the stop flag so the daemon always ends.
AGENT = """import json, os, sys
from pathlib import Path
obs = Path(os.environ["OBS"])
plan = json.loads((obs / "plan.json").read_text())
calls = obs / "agent_calls"
n = len(calls.read_text().splitlines()) if calls.exists() else 0
with calls.open("a") as out:
    out.write(json.dumps(sys.argv[1:]) + "\\n")
(obs / "agent_cwd").write_text(os.getcwd())
state = Path("state")
if plan[n]["lock"]:  # no write to the ledger can succeed, in place or by rename
    (state / "budget_ledger.json").chmod(0o444)
    state.chmod(0o555)
if n + 1 >= len(plan):
    state.chmod(0o755)
    (state / "MEDITATION_STOP").touch()
sys.stdout.buffer.write(plan[n]["output"].encode("utf-8"))
sys.exit(plan[n]["rc"])
"""
# Healthy until the first cycle has run, then behaves as $AFTER says.
VALIDATOR = """if [ -f "$OBS/agent_calls" ]; then
  case "$AFTER" in dead) exit 1 ;; warn) echo "WARN new problem" ;; esac
fi
echo "Summary: checked"
"""


def _stream(cost_json: str | None) -> str:
    cost = "" if cost_json is None else f', "total_cost_usd": {cost_json}'
    return '{"type": "assistant"}\n{"type": "result", "result": "done"' + cost + "}\n"


def _cycle(cost_json: str | None = None, rc: int = 0, output: str | None = None,
           lock: bool = False) -> dict:
    return {"output": _stream(cost_json) if output is None else output, "rc": rc, "lock": lock}


def _group_alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
    except (ProcessLookupError, PermissionError):  # macOS: EPERM for an exited group
        return False
    return True


class Daemon:
    def __init__(self, tmp_path: Path):
        self.tmp, self.obs, self.repo = tmp_path, tmp_path / "obs", tmp_path / "repo"
        self.obs.mkdir()
        self.ledger_path = self.repo / "state/budget_ledger.json"
        _script(self.repo / "bin/ronin-daemon.sh", (ROOT / "bin/ronin-daemon.sh").read_text("utf-8"))
        _script(self.repo / "bin/lib_pro_gate.sh", "require_pro() { return 0; }\n")
        _script(self.repo / "prompts/meditation_cycle.md", "stub prompt\n")
        _script(self.repo / "state/MEDITATION_STATE.json",
                json.dumps({"backlog": [{"id": "b1", "status": "approved"}]}))
        # Tracked, as in the product repo: discarding a cycle with `git checkout -- .`
        # must not discard the spend with it.
        shutil.copyfile(ROOT / "state/budget_ledger.json", self.ledger_path)
        stubs = tmp_path / "stubs"
        _script(stubs / "claude", f"#!{sys.executable}\n{AGENT}")
        _script(stubs / "sleep", "#!/bin/sh\nexit 0\n")
        # Without a `timeout` command the script's watchdog would use the stub sleep and
        # kill every cycle at once. A timed-out cycle is a stub agent exiting 124.
        _script(stubs / "timeout",
                '#!/bin/sh\nwhile [ $# -gt 0 ] && [ "$1" != claude ]; do shift; done\nexec "$@"\n')
        self.validator = _script(tmp_path / "validate.sh", VALIDATOR)
        self.stubs = stubs

    def run(self, *plan: dict, budget: str = "5.00", after: str = "ok", commit: bool = True,
            check: bool = True):
        """Run the daemon to its end. check=False: it may refuse to start or exit non-zero."""
        (self.obs / "plan.json").write_text(json.dumps(plan))
        (self.obs / "agent_calls").unlink(missing_ok=True)
        (self.repo / "state/MEDITATION_STOP").unlink(missing_ok=True)
        if commit:
            _commit_all(self.repo)
        env = _env(self.tmp, self.stubs, OBS=str(self.obs), AFTER=after, REPO_DIR=str(self.repo),
                   DAILY_BUDGET_USD=budget, CYCLE_COST_USD=str(FALLBACK), COOLDOWN="0",
                   VALIDATE_CMD=f"sh {self.validator}")
        with (self.obs / "log").open("w") as log:
            process = subprocess.Popen(["bash", str(self.repo / "bin/ronin-daemon.sh")],
                                       cwd=self.repo, env=env, stdin=subprocess.DEVNULL,
                                       stdout=log, stderr=log, start_new_session=True)
            try:
                rc = process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                raise
            finally:
                (self.repo / "state").chmod(0o755)
        self.output = (self.obs / "log").read_text("utf-8")
        if check:
            assert rc == 0, self.output
            assert self.agent_args, self.output
        return self

    def arm_from(self, caller: Path):
        """`bin/ronin arm` with the real daemon; returns once the daemon has ended."""
        (self.obs / "plan.json").write_text(json.dumps([_cycle("0.1")]))
        shutil.copy2(ROOT / "bin/ronin", self.repo / "bin/ronin")
        _script(self.stubs / "curl", "#!/bin/sh\nexit 1\n")
        _commit_all(self.repo)
        env = _env(self.tmp, self.stubs, OBS=str(self.obs), AFTER="ok", COOLDOWN="0",
                   VALIDATE_CMD=f"sh {self.validator}")
        with (self.obs / "log").open("w") as log:
            process = subprocess.Popen(["bash", str(self.repo / "bin/ronin"), "arm"], cwd=caller,
                                       env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                       start_new_session=True)
        try:
            process.wait(timeout=60)
        finally:  # the daemon shares the group; the stub agent's stop flag ends it
            deadline = time.monotonic() + 30
            while _group_alive(process.pid):
                if time.monotonic() > deadline:
                    os.killpg(process.pid, signal.SIGKILL)
                    pytest.fail("the daemon did not stop")
                time.sleep(0.05)
        self.output = (self.obs / "log").read_text("utf-8")
        return self

    @property
    def agent_args(self) -> list[list[str]]:
        calls = self.obs / "agent_calls"
        return [json.loads(x) for x in calls.read_text().splitlines()] if calls.exists() else []

    @property
    def spent(self) -> float:
        return json.loads(self.ledger_path.read_text())["spent_usd"]

    def caps(self) -> list[float | None]:
        """The --max-budget-usd value of each call; None where the flag is missing."""
        found = []
        for args in self.agent_args:
            words = [w for a in args for w in (a.split("=", 1) if a.startswith("--max-budget-usd=") else [a])]
            flag = "--max-budget-usd"
            found.append(float(words[words.index(flag) + 1]) if flag in words else None)
        return found


@pytest.fixture
def daemon(tmp_path):
    return Daemon(tmp_path)


def test_ledger_adds_the_cost_each_cycle_reported(daemon):
    daemon.run(_cycle("0.4321"), _cycle("0.25"))
    assert daemon.spent == pytest.approx(0.6821)


@pytest.mark.parametrize("cycle", [
    pytest.param(_cycle(None), id="missing"),
    pytest.param(_cycle('"unknown"'), id="string"),
    pytest.param(_cycle("null"), id="null"),
    pytest.param(_cycle("true"), id="boolean"),
    pytest.param(_cycle("-0.4"), id="negative"),
    pytest.param(_cycle("NaN"), id="nan"),
    pytest.param(_cycle("Infinity"), id="infinity"),
    pytest.param(_cycle("1e999"), id="overflow"),
    pytest.param(_cycle(output=""), id="empty-output"),
    pytest.param(_cycle(output="not json\n"), id="not-json"),
    pytest.param(_cycle(output="", rc=1), id="failed-without-output"),
])
def test_unusable_reported_cost_falls_back_to_the_estimate(daemon, cycle):
    daemon.run(cycle)
    assert daemon.spent == pytest.approx(FALLBACK)


RESULT = '{"type": "result", "result": "%s", "total_cost_usd": 0.6}\n'


@pytest.mark.parametrize("output", [
    pytest.param(RESULT % "a\u0085b", id="U+0085-in-text"),
    pytest.param(RESULT % "a\u2028b", id="U+2028-in-text"),
    pytest.param(RESULT % "done" + '{"type": "system"}\n', id="json-line-after"),
    pytest.param(RESULT % "done" + '{"type": "system", "total_cost_usd": null}\n', id="unusable-cost-after"),
    pytest.param('{"type": "result", "total_cost_usd": 9.5}\n' + RESULT % "done", id="earlier-cost"),
])
def test_cost_comes_from_the_last_line_with_a_usable_one(daemon, output):
    daemon.run(_cycle(output=output))
    assert daemon.spent == pytest.approx(0.6)


@pytest.mark.parametrize("output", ["", _stream(None)], ids=["no-output", "no-cost"])
@pytest.mark.parametrize("rc", [124, 137, 143])
def test_killed_cycle_without_a_cost_uses_up_its_whole_cap(daemon, rc, output):
    daemon.ledger_path.write_text(json.dumps(
        {"date": date.today().isoformat(), "spent_usd": 0.5, "daily_limit_usd": 2.0, "cycles": 1}))
    daemon.run(*[_cycle(output=output, rc=rc)] * 3, budget="2.00")
    assert (len(daemon.agent_args), daemon.spent) == (1, pytest.approx(2.0)), daemon.output


@pytest.mark.parametrize("after", ["ok", "warn"])
@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_daemon_stops_when_the_ledger_cannot_be_written(daemon, after):
    daemon.run(_cycle("0.25", lock=True), _cycle("0.25"), _cycle("0.25"), after=after, check=False)
    assert len(daemon.agent_args) == 1, daemon.output


@pytest.mark.parametrize("damaged", ['{"date": "%s", "spent_usd": 2.0, "dai', ""],
                         ids=["truncated", "empty"])
def test_damaged_ledger_runs_no_cycle_and_is_left_alone(daemon, damaged):
    damaged = damaged.replace("%s", date.today().isoformat())
    daemon.ledger_path.write_text(damaged)
    daemon.run(_cycle("0.25"), check=False)
    assert (len(daemon.agent_args), daemon.ledger_path.read_text()) == (0, damaged), daemon.output


def test_missing_ledger_is_created(daemon):
    daemon.ledger_path.unlink()
    daemon.run(_cycle("0.25"))
    assert daemon.spent == pytest.approx(0.25)


@pytest.mark.parametrize("staged", [False, True], ids=["unstaged", "staged"])
def test_daemon_starts_again_the_same_day_and_keeps_todays_spend(daemon, staged):
    daemon.run(_cycle("0.5"))
    if staged:
        _git(daemon.repo, "add", "state/budget_ledger.json")
    assert "state/budget_ledger.json" in _git(daemon.repo, "status", "--porcelain")
    daemon.run(_cycle("0.25"), commit=False, check=False)
    assert daemon.spent == pytest.approx(0.75), daemon.output


@pytest.mark.parametrize("staged", [False, True], ids=["unstaged", "staged"])
def test_any_other_tracked_change_still_refuses_to_start(daemon, staged):
    daemon.run(_cycle("0.5"))  # leaves the ledger changed as well
    (daemon.repo / "prompts/meditation_cycle.md").write_text("edited\n")
    if staged:
        _git(daemon.repo, "add", "prompts/meditation_cycle.md")
    daemon.run(_cycle("0.25"), commit=False, check=False)
    assert daemon.agent_args == [], daemon.output


def test_arm_from_another_folder_runs_the_daemon_in_the_product_folder(daemon, tmp_path):
    caller = tmp_path / "caller"
    caller.mkdir()
    daemon.arm_from(caller)
    cwd = daemon.obs / "agent_cwd"
    assert cwd.exists(), daemon.output
    assert os.path.samefile(cwd.read_text(), daemon.repo)


def test_arm_from_another_folder_leaves_nothing_there(daemon, tmp_path):
    caller = tmp_path / "caller"
    caller.mkdir()
    daemon.arm_from(caller)
    assert sorted(p.name for p in caller.iterdir()) == []


def test_every_cycle_is_capped_at_the_amount_left_today(daemon):
    daemon.ledger_path.write_text(json.dumps(
        {"date": date.today().isoformat(), "spent_usd": 0.5, "daily_limit_usd": 2.0, "cycles": 1}))
    daemon.run(_cycle("0.75"), _cycle("0.25"), budget="2.00")
    assert daemon.caps() == [pytest.approx(1.5), pytest.approx(0.75)]


@pytest.mark.parametrize("cycle, after, expected", [
    pytest.param(_cycle("0.6", rc=1), "ok", 0.6, id="failed"),
    pytest.param(_cycle("0.6", rc=124), "ok", 0.6, id="timed-out"),
    pytest.param(_cycle("0.6", rc=137), "ok", 0.6, id="killed"),
    pytest.param(_cycle("0.6", rc=143), "ok", 0.6, id="terminated"),
    pytest.param(_cycle("0.6"), "warn", 0.6, id="discarded-by-warn-ratchet"),
    pytest.param(_cycle("0.6"), "dead", 0.6, id="discarded-by-dead-validator"),
])
def test_unsuccessful_cycle_still_counts_its_cost(daemon, cycle, after, expected):
    daemon.run(cycle, after=after)
    assert daemon.spent == pytest.approx(expected), daemon.output


def test_daemon_halts_once_real_spend_reaches_the_daily_budget(daemon):
    daemon.run(*[_cycle("0.5")] * 4, budget="1.00")
    assert len(daemon.agent_args) == 2, daemon.output


# ── C. bin/review_pending_patch.py ────────────────────────────────────────────

DIFF = ("diff --git a/file.txt b/file.txt\n--- a/file.txt\n+++ b/file.txt\n"
        "@@ -1 +1 @@\n-before\n+after\n")


class PatchReview:
    """The CLI in a copied tree with agentica_core as its child, its sibling, or both.

    `git_top` is the folder made a git repo, relative to tmp_path. The default is a
    separate repo named by AGENTICA_REPO_ROOT; any other choice leaves that unset.
    """

    def __init__(self, tmp_path: Path, layout: str, git_top: str | None = "target"):
        self.tmp = tmp_path
        self.repo_env = {"AGENTICA_REPO_ROOT": str(tmp_path / "target")} if git_top == "target" else {}
        self.product = tmp_path / "parent/product"
        self.state = self.product / "state"
        self.state.mkdir(parents=True)
        self.ledger = self.state / "review_ledger.jsonl"
        (self.product / "bin").mkdir()
        shutil.copy2(ROOT / "bin/review_pending_patch.py", self.product / "bin")
        home = self.product.parent if layout == "sibling" else self.product
        shutil.copytree(ROOT / "agentica_core", home / "agentica_core",
                        ignore=shutil.ignore_patterns("__pycache__", "tests"))
        if layout == "both":
            _script(self.product.parent / "agentica_core/__init__.py",
                    "raise ImportError('the sibling package was imported')\n")
        # The patched file exists at every level, so an apply in the wrong place would show.
        (tmp_path / "target").mkdir()
        self.copies = {name: tmp_path / name / "file.txt"
                       for name in ("target", ".", "parent", "parent/product")}
        for copy in self.copies.values():
            copy.write_text("before\n")
        items = []
        for name in ("reject", "apply"):
            patch = self.state / f"pending_remediation_{name}.patch"
            patch.write_text(DIFF)
            items.append({
                "id": f"hitl-{name}", "source": "reflex_patch", "status": "pending",
                "tier_assigned": "hitl", "skill": "/repair", "command": "/repair",
                "metric_id": "arts:Test", "pillar": "Arts", "blast_radius": "repo",
                "reversible": True, "context": f"Patch awaiting review. patch={patch}. Audited.",
            })
        self.queue = self.state / "hitl_queue.json"
        self.queue.write_text(json.dumps({"schema_version": 1, "items": items}))
        if git_top:
            _commit_all(tmp_path / git_top)

    def drop_queue_item(self, name: str) -> None:
        data = json.loads(self.queue.read_text())
        data["items"] = [i for i in data["items"] if i["id"] != f"hitl-{name}"]
        self.queue.write_text(json.dumps(data))

    def patched(self) -> list[str]:
        return [name for name, copy in self.copies.items() if copy.read_text() != "before\n"]

    def review(self, name: str, check: bool = True) -> subprocess.CompletedProcess:
        # Push-on-approve stays at its default (on). The non-loopback base makes the engine
        # refuse a dispatch before it opens a socket, and log the attempt.
        env = _env(self.tmp, PYTHONNOUSERSITE="1", BUSHIDO_PUSH_API_BASE="http://dispatch.invalid",
                   **self.repo_env)
        done = subprocess.run(
            [sys.executable, str(self.product / "bin/review_pending_patch.py"),
             f"--{name}", f"pending_remediation_{name}.patch"],
            cwd=self.tmp, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        if check:
            assert done.returncode == 0, done.stdout + done.stderr
        return done

    def status(self, name: str) -> str:
        items = json.loads((self.state / "hitl_queue.json").read_text())["items"]
        return next(i["status"] for i in items if i["id"] == f"hitl-{name}")

    def rows(self) -> list[dict]:
        return [json.loads(x) for x in self.ledger.read_text().splitlines()] if self.ledger.exists() else []


@pytest.mark.parametrize("name, settled", [("reject", "rejected"), ("apply", "done")])
@pytest.mark.parametrize("layout", ["child", "sibling", "both"])
def test_review_settles_the_matching_queue_item(tmp_path, layout, name, settled):
    rig = PatchReview(tmp_path, layout)
    done = rig.review(name)
    assert (rig.status(name), done.stderr) == (settled, "")


# The brief does not fix the word recorded for an apply, so both natural ones pass.
@pytest.mark.parametrize("name, actions", [("reject", {"reject"}), ("apply", {"apply", "approve"})])
@pytest.mark.parametrize("layout", ["child", "sibling"])
def test_review_adds_exactly_one_ledger_row(tmp_path, layout, name, actions):
    rig = PatchReview(tmp_path, layout)
    rig.review(name)
    rows = rig.rows()
    assert [r["queue_id"] for r in rows] == [f"hitl-{name}"]
    assert rows[0]["action"] in actions


def test_ledger_chain_verifies_after_one_apply_and_one_reject(tmp_path):
    rig = PatchReview(tmp_path, "child")
    rig.review("apply")
    rig.review("reject")
    result = chain_ledger.verify_chain(rig.ledger)
    assert (result["ok"], result["chained"], result["unchained"]) == (True, 2, 0), result


@pytest.mark.parametrize("layout", ["child", "sibling"])
def test_apply_never_dispatches_a_run(tmp_path, layout):
    rig = PatchReview(tmp_path, layout)
    rig.review("apply")
    assert rig.status("apply") == "done"
    events = rig.state / "autonomic_events.jsonl"
    assert "hitl_push" not in (events.read_text() if events.exists() else "")


@pytest.mark.parametrize("layout, git_top", [
    pytest.param("child", "parent/product", id="shipped-layout"),
    pytest.param("sibling", ".", id="older-layout"),
])
def test_apply_finds_the_repo_without_an_environment_variable(tmp_path, layout, git_top):
    rig = PatchReview(tmp_path, layout, git_top)
    rig.review("apply")
    assert rig.patched() == [git_top]


@pytest.mark.parametrize("git_top", [None, "parent", "."],
                         ids=["no-repo", "parent-is-a-repo", "grandparent-is-a-repo"])
def test_apply_changes_nothing_when_the_product_is_not_the_top_of_a_repo(tmp_path, git_top):
    rig = PatchReview(tmp_path, "child", git_top)
    done = rig.review("apply", check=False)
    left = (rig.state / "pending_remediation_apply.patch").exists()
    assert (rig.patched(), left, rig.status("apply"), rig.rows()) == ([], True, "pending", [])
    assert done.returncode != 0, done.stdout


@pytest.mark.parametrize("queue", ["no-queue-file", "no-matching-item"])
@pytest.mark.parametrize("name, actions", [("reject", {"reject"}), ("apply", {"apply", "approve"})])
def test_patch_without_a_queue_item_still_gets_one_ledger_row(tmp_path, name, actions, queue):
    rig = PatchReview(tmp_path, "child")
    if queue == "no-queue-file":
        rig.queue.unlink()
    else:
        rig.drop_queue_item(name)
    rig.review(name)
    rows = rig.rows()
    assert len(rows) == 1, rows
    assert rows[0]["action"] in actions
    assert f"pending_remediation_{name}.patch" in json.dumps(rows[0])
    result = chain_ledger.verify_chain(rig.ledger)
    assert (result["ok"], result["chained"], result["unchained"]) == (True, 1, 0), result


@pytest.mark.parametrize("queued", [True, False], ids=["queued", "not-queued"])
def test_failed_apply_writes_no_ledger_row(tmp_path, queued):
    rig = PatchReview(tmp_path, "child")
    if not queued:
        rig.drop_queue_item("apply")
    (rig.state / "pending_remediation_apply.patch").write_text(DIFF.replace("-before", "-other"))
    done = rig.review("apply", check=False)
    assert (done.returncode != 0, rig.rows()) == (True, [])
