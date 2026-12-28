"""Acceptance tests: a recorder hook that drifted from its record, patch review, scrubber speed.

S4. A recorder hook removed by hand means off; one without a manifest record means on; an
    edited one is not touched by `recorder off`.
S5. With the review log writable but state/ read-only, apply and reject change nothing.
S6. A long database link with no "@" does not stall the secret scrubber.
"""
from __future__ import annotations

import json
import os
import re
import time

import pytest

from test_installer_order_and_recorder import (PASSWORD, RECORDER, USER_HOOKS, DIFF, Product, Review,
                                               Scrubber, _link)


@pytest.fixture
def installed(tmp_path):
    product = Product(tmp_path)
    product.populate(product.root)
    product.settings.write_text(json.dumps(USER_HOOKS))
    product.samurai("install")
    return product


def _status(product) -> str:
    out = product.samurai("recorder", "status").out
    found = re.search(r"(?i)recorder:\s*(on|off)\b", out)
    assert found, out
    return found[1].lower()


def _delete_hook_by_hand(product) -> None:
    data = product.data()
    data["hooks"]["SessionEnd"] = [g for g in data["hooks"]["SessionEnd"]
                                   if RECORDER not in json.dumps(g)]
    product.settings.write_text(json.dumps(data))


@pytest.fixture
def deleted(installed):
    installed.samurai("recorder", "on")
    _delete_hook_by_hand(installed)
    return installed


@pytest.fixture
def unrecorded(installed):
    """The hook is in the settings but the manifest knows nothing of it, as after a
    restored config backup."""
    installed.samurai("recorder", "on")
    with_hook = installed.settings.read_text()
    installed.samurai("recorder", "off")
    installed.settings.write_text(with_hook)
    return installed


def _assert_uninstalled(product) -> None:
    text = product.settings.read_text()
    assert RECORDER not in text and "prompt_injection_guard" not in text, text
    assert product.commands("SessionEnd") == ["echo user_end"]


def test_s4_deleted_hook_status_says_off(deleted):
    assert _status(deleted) == "off"


def test_s4_deleted_hook_is_not_a_doctor_mismatch(deleted):
    out = deleted.samurai("doctor").out
    assert "mismatch" not in out.lower(), out


def test_s4_deleted_hook_install_succeeds_and_does_not_re_add_it(deleted):
    deleted.samurai("install")
    assert deleted.recorder_groups() == []
    assert _status(deleted) == "off"


def test_s4_deleted_hook_recorder_on_adds_it_again_once(deleted):
    deleted.samurai("recorder", "on")
    assert len(deleted.recorder_groups()) == 1
    assert _status(deleted) == "on"
    deleted.samurai("doctor")


def test_s4_deleted_hook_uninstall_needs_no_force(deleted):
    deleted.samurai("uninstall")
    _assert_uninstalled(deleted)


def test_s4_unrecorded_hook_status_says_on(unrecorded):
    assert len(unrecorded.recorder_groups()) == 1
    assert _status(unrecorded) == "on"


def test_s4_unrecorded_hook_recorder_off_removes_it(unrecorded):
    unrecorded.samurai("recorder", "off")
    assert unrecorded.recorder_groups() == []
    assert unrecorded.commands("SessionEnd") == ["echo user_end"]
    assert _status(unrecorded) == "off"


def test_s4_unrecorded_hook_uninstall_removes_it(unrecorded):
    unrecorded.samurai("uninstall")
    _assert_uninstalled(unrecorded)


@pytest.mark.parametrize("edit", ["timeout", "command"])
@pytest.mark.parametrize("record", ["recorded", "unrecorded"])
def test_s4_recorder_off_refuses_an_edited_hook(request, record, edit):
    if record == "recorded":
        product = request.getfixturevalue("installed")
        product.samurai("recorder", "on")
    else:
        product = request.getfixturevalue("unrecorded")
    data = product.data()
    (hook,) = [h for g in data["hooks"]["SessionEnd"] for h in g["hooks"] if RECORDER in h["command"]]
    hook[edit] = 99 if edit == "timeout" else hook["command"] + " --mine"
    product.settings.write_text(json.dumps(data))
    before = product.settings.read_bytes()
    done = product.samurai("recorder", "off", check=False)
    assert done.returncode != 0 and "Traceback" not in done.out, done.out
    assert product.settings.read_bytes() == before


# ── T3. a recorder hook edited by hand ───────────────────────────────────────

@pytest.fixture(params=["recorded", "unrecorded"])
def edited(request, installed):
    """The user raised the hook's timeout; `unrecorded` also lost the manifest record."""
    installed.samurai("recorder", "on")
    if request.param == "unrecorded":
        with_hook = installed.settings.read_text()
        installed.samurai("recorder", "off")
        installed.settings.write_text(with_hook)
    data = installed.data()
    (hook,) = [h for g in data["hooks"]["SessionEnd"] for h in g["hooks"] if RECORDER in h["command"]]
    hook["timeout"] = 60
    installed.settings.write_text(json.dumps(data))
    return installed


def test_t3_status_says_on(edited):
    assert _status(edited) == "on"


@pytest.mark.parametrize("action", ["on", "off"])
def test_t3_recorder_on_and_off_refuse_and_change_nothing(edited, action):
    before = edited.settings.read_bytes()
    done = edited.samurai("recorder", action, check=False)
    assert done.returncode != 0 and "Traceback" not in done.out, done.out
    assert edited.settings.read_bytes() == before


def test_t3_plain_install_succeeds_and_leaves_the_hook_alone(edited):
    before = edited.recorder_groups()
    edited.samurai("install")
    assert edited.recorder_groups() == before


def test_t3_uninstall_refuses_instead_of_saying_it_is_clean(edited):
    done = edited.samurai("uninstall", check=False)
    assert done.returncode != 0 and "Traceback" not in done.out, done.out
    assert len(edited.recorder_groups()) == 1


# ── T6. read-only patch archive ──────────────────────────────────────────────

@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
@pytest.mark.parametrize("queued", [True, False], ids=["queued", "not-queued"])
@pytest.mark.parametrize("action, folder", [("apply", "patch_archive/applied"), ("apply", "patch_archive"),
                                            ("reject", "patch_archive/rejected"), ("reject", "patch_archive")])
def test_t6_read_only_archive_refuses_before_changing_anything(tmp_path, action, folder, queued):
    rig = Review(tmp_path, queued)
    rig.ledger.touch()
    queue = rig.queue.read_bytes()
    target = rig.state / folder
    target.mkdir(parents=True)
    target.chmod(0o555)
    try:
        done = rig.run(action)
    finally:
        target.chmod(0o755)
    assert done.returncode == 1, done.stdout + done.stderr
    assert "Traceback" not in done.stderr, done.stderr
    assert (rig.root / "file.txt").read_text() == "before\n", "the tree was changed"
    assert rig.patch.is_file() and rig.patch.read_text() == DIFF
    assert rig.queue.read_bytes() == queue and rig.ledger.read_bytes() == b""


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
@pytest.mark.parametrize("queued", [True, False], ids=["queued", "not-queued"])
@pytest.mark.parametrize("action", ["apply", "reject"])
def test_s5_read_only_state_folder_refuses_before_changing_anything(tmp_path, action, queued):
    rig = Review(tmp_path, queued)
    rig.ledger.touch()
    queue = rig.queue.read_bytes()
    rig.state.chmod(0o555)
    try:
        done = rig.run(action)
    finally:
        rig.state.chmod(0o755)
    assert done.returncode == 1, done.stdout + done.stderr
    assert (rig.root / "file.txt").read_text() == "before\n", "the tree was changed"
    assert rig.patch.is_file() and rig.patch.read_text() == DIFF
    assert rig.queue.read_bytes() == queue and rig.ledger.read_bytes() == b""


HOSTILE = "postgres" + "://a:" + "x" * 200_000


def _seconds(scrubber, how: str) -> float:
    started = time.monotonic()
    if how == "tool-output":
        assert scrubber.run({"tool_name": "Bash", "tool_response": HOSTILE}) == 0
    elif how == "outbound-command":
        scrubber.run({"tool_name": "Bash", "tool_input": {"command": "curl -d " + HOSTILE}}, "--pre")
    else:
        scrubber.redact_file(HOSTILE)
    return time.monotonic() - started


@pytest.mark.parametrize("how", ["tool-output", "outbound-command", "high-risk-file"])
def test_s6_a_long_link_without_an_at_sign_scans_in_under_two_seconds(tmp_path, how):
    seconds = _seconds(Scrubber(tmp_path), how)
    assert seconds < 2, f"{seconds:.2f}s"


def test_s6_guard_a_real_link_after_the_long_one_is_still_redacted(tmp_path):
    after = Scrubber(tmp_path).redact_file(HOSTILE + "\n" + _link("postgres", "db.internal.test") + "\n")
    assert PASSWORD not in after
