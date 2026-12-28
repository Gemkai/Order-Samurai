"""Week-by-week readings behind the Reports tab's weekly audit."""
import json
from datetime import datetime, timezone

from agentica_core import insights

NOW = datetime(2026, 12, 24, tzinfo=timezone.utc)  # 2026-W52


def _pillars(group, metric, **env):
    return {"arts": {group: {metric: {"val": "1", "is_simulated": False, **env}}}}


def _store(tmp_path, *rows):
    path = tmp_path / "metrics_history.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows) + "not json\n", encoding="utf-8")
    return path


def _week(week, monday, values, **extra):
    return {"ts": f"{monday}T00:00:00+00:00", "week": week, "kind": "weekly", "values": values, **extra}


def test_reads_finished_weeks_oldest_first(tmp_path):
    key = "arts/Docs/Doc_Parity_Issues"
    store = _store(
        tmp_path,
        _week("2026-W51", "2026-12-14", {key: 9}),
        _week("2026-W50", "2026-12-07", {key: 12}),
        _week("2026-W52", "2026-12-21", {key: 1}),
        {"ts": "2026-12-20T00:00:00+00:00", "week": "2026-W51", "kind": "live", "values": {key: 99}},
    )
    trends = insights.weekly_trends(_pillars("Docs", "Doc_Parity_Issues"), store, now=NOW)
    assert trends == {key: [{"label": "2026-12-07", "value": 12}, {"label": "2026-12-14", "value": 9}]}


def test_leaves_out_carried_values_and_single_readings(tmp_path):
    key = "arts/Docs/Doc_Parity_Issues"
    store = _store(
        tmp_path,
        _week("2026-W49", "2026-11-30", {key: 12}),
        _week("2026-W50", "2026-12-07", {key: 12}, carried_forward=[key]),
    )
    assert insights.weekly_trends(_pillars("Docs", "Doc_Parity_Issues"), store, now=NOW) == {}


def test_divides_per_session_metrics_by_that_weeks_sessions(tmp_path):
    key, sessions = "arts/Interaction/Rework_Loops", "bow/Activity/Session_Count"
    store = _store(
        tmp_path,
        _week("2026-W49", "2026-11-30", {key: 10}),  # no session count: no honest rate
        _week("2026-W50", "2026-12-07", {key: 30, sessions: 20}),
        _week("2026-W51", "2026-12-14", {key: 10, sessions: 40}),
    )
    trends = insights.weekly_trends(_pillars("Interaction", "Rework_Loops"), store, now=NOW)
    assert [p["value"] for p in trends[key]] == [1.5, 0.25]


def test_keeps_the_newest_weeks_and_skips_simulated_metrics(tmp_path):
    key = "arts/Docs/Doc_Parity_Issues"
    store = _store(tmp_path, *[_week(f"2026-W{w}", f"2026-10-{w - 30:02d}", {key: w}) for w in range(35, 47)])
    trends = insights.weekly_trends(_pillars("Docs", "Doc_Parity_Issues"), store, now=NOW)
    assert [p["value"] for p in trends[key]] == list(range(39, 47))
    assert insights.weekly_trends(_pillars("Docs", "Doc_Parity_Issues", is_simulated=True), store, now=NOW) == {}
    assert insights.weekly_trends(_pillars("Docs", "Doc_Parity_Issues"), tmp_path / "none.jsonl", now=NOW) == {}
