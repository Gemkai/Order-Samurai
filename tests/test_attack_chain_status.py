"""The attack-chain list must not claim a detection the installed hooks don't have."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAXONOMY = json.loads((ROOT / "state/kill_chain_taxonomy.json").read_text(encoding="utf-8"))
CHAINS = TAXONOMY["chains"]
CLI = (ROOT / "bin/samurai").read_text(encoding="utf-8")


def _installed_hooks():
    return dict(re.findall(r'^(GUARD_SCRIPT|SCRUBBER_SCRIPT) = "(\w+)\.py"', CLI, re.MULTILINE)).values()


def test_every_status_is_defined_and_fourteen_chains_are_listed():
    assert [c["id"] for c in CHAINS] == list(range(1, 15))
    assert {c["status"] for c in CHAINS} <= set(TAXONOMY["status_meaning"])


def test_a_detected_chain_names_an_installed_hook_that_logs_its_id():
    hooks = set(_installed_hooks())
    assert len(hooks) == 2
    for chain in CHAINS:
        if chain["status"] == "planned":
            assert chain["detection_points"] == [] and chain["planned_detection_points"], chain["id"]
            continue
        assert chain["detection_points"], chain["id"]
        for name in chain["detection_points"]:
            assert name in hooks, f"chain {chain['id']} names {name}, which is not an installed hook"
            source = (ROOT / "bin" / f"{name}.py").read_text(encoding="utf-8")
            assert re.search(rf'"chain_id"\]?\s*[:=]\s*{chain["id"]}\b', source), chain["id"]
        if chain["status"] == "partial":
            assert chain["coverage"], chain["id"]


def test_a_chain_the_hooks_log_is_not_listed_as_planned():
    logged = set()
    for name in _installed_hooks():
        source = (ROOT / "bin" / f"{name}.py").read_text(encoding="utf-8")
        logged |= {int(n) for n in re.findall(r'"chain_id"\]?\s*[:=]\s*(\d+)', source)}
    assert logged == {c["id"] for c in CHAINS if c["status"] != "planned"}


def test_the_threat_model_names_every_guard_file_and_the_current_counts():
    text = (ROOT / "docs/THREAT_MODEL.md").read_text(encoding="utf-8")
    for path in re.findall(r"`((?:bin|api)/[\w/.-]+)`", text):
        assert (ROOT / path).exists(), path
    assert "Two are partly detected" in text and "Twelve are planned" in text
    assert sum(c["status"] == "partial" for c in CHAINS) == 2
    assert sum(c["status"] == "planned" for c in CHAINS) == 12
    for risk in range(1, 11):
        assert f"ASI{risk:02d} " in text
