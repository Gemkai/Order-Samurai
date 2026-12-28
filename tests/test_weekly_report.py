"""The per-week telemetry report must be written from real-shaped session records."""
import json
from datetime import datetime, timedelta, timezone

from agentica_core import aggregate as agg
from agentica_core import weekly_report


def _records(monday: str, count: int) -> list[dict]:
    start = datetime.fromisoformat(monday).replace(tzinfo=timezone.utc)
    return [agg.normalize_entry({
        "timestamp": (start + timedelta(hours=i)).isoformat(), "session_id": f"{monday}-{i}", "project": "sample",
        "outcome": "success", "latency_ms": 2000, "tokens": 1000, "tool_calls": 5, "turns": 3,
    }, platform="claude") for i in range(count)]


def test_generates_a_report_per_week_with_metrics_on_target(tmp_path, monkeypatch):
    records = _records("2026-12-07", 4) + _records("2026-12-14", 6)
    monkeypatch.setattr(agg, "list_platforms", lambda: ["claude"])
    monkeypatch.setattr(agg, "load_records", lambda platform: records)
    monkeypatch.setattr(weekly_report, "_load_payload", dict)

    weekly_report.generate(directory=tmp_path)

    assert {e["week"]: e["records"] for e in json.loads((tmp_path / "index.json").read_text())} == {
        "2026-W50": 4, "2026-W51": 6}
    first, second = ((tmp_path / f"2026-W{w}__claude.md").read_text(encoding="utf-8") for w in (50, 51))
    assert "| Pillar | On target | |" in first  # one week: a table
    assert "<svg" in second and "graded metrics on target" in second  # two weeks: a line per pillar
    assert "This week: Bow " in second  # the counts behind the percentages
    assert "/100" not in first + second
