"""Installer sample data and the patch review log.

Every script under test runs as a subprocess on a copy in tmp_path, with a temporary
HOME, stub commands on PATH and file:// downloads. Nothing here opens a socket.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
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
