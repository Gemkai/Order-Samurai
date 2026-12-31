#!/usr/bin/env python3
"""Measure a rival on the 25 seeded cases in tests/rival_fixtures, with the real tool and your quota.

  python3 tools/rival_check.py codex [--case NAME] [--out results.json]
  python3 tools/rival_check.py openai    (billed to your API key)

Each case runs in its own empty folder that holds only its evidence file. The expected answer is never
shown. The tool's own output is saved, to see what else it read. Nothing in this project changes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "bin")]
import run_agent  # noqa: E402

CASES = ROOT / "tests" / "rival_fixtures"
# The last part stops a rival that answers "suspect" to everything from passing.
GATE = "at least 9 of the 11 wrong findings not confirmed; of the 8 right ones, at most 1 refuted and at least 6 confirmed"


def disguise(text: str) -> str:
    """Rename the metric. In the first run a rival searched the disk for its name and found the answer key."""
    return re.sub(r"Synthetic_\w+", lambda m: "Metric_" + hashlib.sha256(m.group().encode()).hexdigest()[:8], text)


def background(finding: dict, rows: str) -> str:
    """What the dashboard would show next to the finding: the date and the earlier value. Without them every
    finding, right or wrong, looks out of date or without a baseline."""
    dates = re.findall(r'"(20\d\d-\d\d-\d\d)', rows)
    before = finding["evidence"]["snapshot"]
    lines = [f"The report was written on {max(dates) if dates else date.today()}. Count time windows back from that day."]
    if isinstance(before, (int, float)):
        lines.append(f"The dashboard recorded {before} for this metric at the previous snapshot.")
    if not dates:
        lines.append(f"The rows below were collected over the {finding['evidence']['window_days']} days before the report.")
    return "\n".join(lines)


def report_for(finding: dict) -> str:
    evidence = finding["evidence"]
    return ("## Summary\nOne finding.\n## Findings\n"
            f"### 1. {finding['reflex_id'].split(':')[-1]} is a real problem\n{finding['root_cause']}\n"
            f"Measured: {evidence['re_measured']}. Before: {evidence['snapshot']}. Window: {evidence['window_days']} days. "
            f"Source: {evidence['source_file']}\nWhat to do: run {finding['proposed_fix']}.\n## Not checked\nNothing\n")


def run_case(tool: str, binary: str, case: Path) -> dict:
    finding = json.loads(disguise((case / "scout_finding.json").read_text()))
    expected = json.loads((case / "expected.json").read_text())["expected_verdict"].lower()
    rows = disguise((case / "evidence.jsonl").read_text())
    prompt = run_agent.rival_prompt(finding["reflex_id"].split(":")[1].title(), "another tool", report_for(finding),
                                    run_agent.without_mentions(f"### Dashboard\n{background(finding, rows)}\n### evidence.jsonl\n{rows}"), [1], tool)
    with tempfile.TemporaryDirectory(prefix="rival-case-") as folder:
        (Path(folder) / "evidence.jsonl").write_text(rows)
        code, answer, log = run_agent.ask_rival(tool, binary, prompt.replace(str(run_agent.ROOT), folder),
                                               run_agent.RIVAL_TRY_S, cwd=folder)
    verdict, reason = run_agent.parse_verdicts(answer, [1]).get(1, ("unchecked", "")) if code == 0 else ("unchecked", "")
    return {"case": case.name, "expected": expected, "verdict": verdict, "reason": reason, "exit": code, "log": log}


def summary(tool: str, rows: list[dict]) -> str:
    table = Counter((r["expected"], r["verdict"]) for r in rows)
    lines = [f"{run_agent.RIVAL_NAMES[tool]}, {date.today()}, {len(rows)} cases"]
    for expected in ("refuted", "confirmed", "suspect"):
        total = sum(n for (e, _), n in table.items() if e == expected)
        got = ", ".join(f"{table[expected, v]} {v}" for v in (*run_agent.VERDICTS, "unchecked") if table[expected, v])
        lines.append(f"  {total} that should be {expected}: {got or 'none run'}")
    if len(rows) == 25:
        # A case the rival did not finish is no catch.
        missed = table["refuted", "confirmed"] + table["refuted", "unchecked"]
        passed = missed <= 2 and table["confirmed", "refuted"] <= 1 and table["confirmed", "confirmed"] >= 6
        lines.append(f"Gate ({GATE}): {'passed' if passed else 'MISSED'}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("tool", choices=(*run_agent.RIVALS, "openai"))
    parser.add_argument("--case", action="append", help="only this case (may be repeated)")
    parser.add_argument("--out", type=Path, help="save every verdict and the tool's own output here")
    args = parser.parse_args()
    binary = run_agent.installed_tools().get(args.tool, "")
    if args.tool == "openai":
        if not run_agent.api_rival.key()[0]:
            print(run_agent.api_rival.how_to_add(), file=sys.stderr)
            return 2
    elif not binary:
        print(f"No `{args.tool}` command was found.", file=sys.stderr)
        return 2
    cases = [c for c in sorted(CASES.iterdir()) if c.is_dir() and (not args.case or c.name in args.case)]
    # One first: a signed-out tool should cost one failed run, not 25.
    rows = [run_case(args.tool, binary, cases[0])]
    if rows[0]["exit"] != 0:
        print(f"{run_agent.RIVAL_NAMES[args.tool]} did not answer:\n{rows[0]['log'][-800:]}", file=sys.stderr)
        return 1
    # One at a time: run_tool handles a stop through a signal, which only the main thread may set.
    for case in cases[1:]:
        rows.append(run_case(args.tool, binary, case))
        print(f"{len(rows)}/{len(cases)} {case.name}: {rows[-1]['verdict']} (expected {rows[-1]['expected']})", flush=True)
    if args.out:
        args.out.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(summary(args.tool, rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
