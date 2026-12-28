"""Weekly ecosystem reports. Telemetry record counts on the dashboard are CUMULATIVE
(append-only); these reports window the data to each ISO week so you see what actually
happened that week, per ecosystem (claude / antigravity / codex).

Each ecosystem cuts across all four pillar areas: Bow=Operations,
Sword=Security, Brush=Architecture & Cost, Arts=Craft & UX. One .md per (week, ecosystem)
is written to the dashboard's public/reports/ (served by `npm run dev`, inside the install;
SAMURAI_REPORTS_DIR overrides it), plus an index.json the Reports tab lists.

  python -m agentica_core.weekly_report            # backfill every week present
  python -m agentica_core.weekly_report --latest   # only the current ISO week
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from . import aggregate as agg
from .report_index import rebuild_index
from .telemetry import iso_week

_THIS = Path(__file__).resolve()


def reports_dir() -> Path:
    """Where reports live: SAMURAI_REPORTS_DIR, else <root>/dashboard-ui/public/reports."""
    override = os.environ.get("SAMURAI_REPORTS_DIR")
    return Path(override) if override else _THIS.parents[1] / "dashboard-ui" / "public" / "reports"


def _fmt(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:,.2f}".rstrip("0").rstrip(".") if v != int(v) else f"{int(v):,}"
    if isinstance(v, int):
        return f"{v:,}"
    return str(v)


def _table(rows: list[tuple[str, object]]) -> str:
    out = ["| Metric | Value |", "| --- | --- |"]
    out += [f"| {k} | {_fmt(v)} |" for k, v in rows]
    return "\n".join(out)


def _security_rows(payload: dict, platform: str) -> list[tuple[str, object]]:
    """Current Sword/security snapshot for an ecosystem ,
    pulled from the live per-platform pillars. Point-in-time, not weekly history."""
    sw = (payload.get("by_platform", {}).get(platform, {}) or {}).get("sword", {})
    rows: list[tuple[str, object]] = []
    for group in sw.values():
        for mk, env in group.items():
            if not env.get("is_simulated"):
                rows.append((mk.replace("_", " "), env.get("val")))
    return rows


_PILLAR_LABEL = {"bow": "Bow (Ops)", "sword": "Sword (Sec)", "brush": "Brush (Arch)", "arts": "Arts (UX)"}
_PILLAR_COLOR = {"bow": "var(--bow)", "sword": "var(--sword)", "brush": "var(--brush)", "arts": "var(--arts)"}

# Hex values matching index.css CSS vars (used in SVG which can't reference CSS vars in attributes)
_PILLAR_HEX = {"bow": "#facc15", "sword": "#ef4444", "brush": "#f472b6", "arts": "#f5f5f5"}


def _rollups(recs: "list[dict]") -> "dict[str, dict]":
    """Each pillar's {worst, passing, graded}: insights.annotate reports counts, not a blended score."""
    from . import insights
    scores = insights.annotate(agg.build_pillars(recs))
    return {pk: scores[pk]["rollup"] for pk in ("bow", "sword", "brush", "arts")}


def _on_target(recs: "list[dict]") -> "dict[str, float | None]":
    """Percent of each pillar's graded metrics that are on target, None when none is graded."""
    return {pk: 100 * r["passing"] / r["graded"] if r["graded"] else None for pk, r in _rollups(recs).items()}


def _on_target_counts(recs: "list[dict]") -> str:
    """This week's counts behind the percentages, since a pillar can have only one graded metric."""
    return ", ".join(f"{pk.capitalize()} {r['passing']} of {r['graded']}" for pk, r in _rollups(recs).items())


def _compute_week_scores(by_week: "dict[str, list]") -> "dict[str, dict[str, float | None]]":
    """Percent of metrics on target for every week bucket. Returns {week: {pillar_key: percent}}."""
    return {w: _on_target(by_week[w]) for w in sorted(by_week)}


def _pillar_trend_svg(week: str, all_week_scores: "dict[str, dict[str, float]]") -> str:
    """Inline SVG line chart: percent of metrics on target, one line per pillar, across the last ≤7 weeks.
    Returns empty string when there are fewer than 2 data points."""
    all_weeks = sorted(all_week_scores)
    if week not in all_weeks:
        return ""
    idx = all_weeks.index(week)
    window = all_weeks[max(0, idx - 6): idx + 1]
    if len(window) < 2:
        return ""

    W, H = 580, 170
    pl, pr, pt, pb = 34, 16, 24, 28
    cw = W - pl - pr
    ch = H - pt - pb
    n = len(window)

    pillars_meta = [
        ("bow",   _PILLAR_HEX["bow"],   "Bow"),
        ("sword", _PILLAR_HEX["sword"], "Sword"),
        ("brush", _PILLAR_HEX["brush"], "Brush"),
        ("arts",  _PILLAR_HEX["arts"],  "Arts"),
    ]

    parts: list[str] = []
    parts.append(f'<rect width="{W}" height="{H}" fill="#0c0c0c" rx="10"/>')

    # Horizontal grid lines
    for score in (25, 50, 75, 100):
        y = pt + (1 - score / 100) * ch
        parts.append(f'<line x1="{pl}" y1="{y:.1f}" x2="{W - pr}" y2="{y:.1f}" stroke="#222" stroke-width="1"/>')
        parts.append(f'<text x="{pl - 4}" y="{y + 3:.1f}" fill="#444" font-size="11" text-anchor="end" font-family="monospace">{score}</text>')

    # One polyline + end dot per pillar
    for pk, color, _label in pillars_meta:
        pts_xy: list[tuple[float, float]] = []
        for i, w in enumerate(window):
            sc = all_week_scores[w].get(pk)
            if sc is None:
                continue
            x = pl + (i / (n - 1)) * cw
            y = pt + (1 - sc / 100) * ch
            pts_xy.append((x, y))
        if len(pts_xy) < 2:
            continue
        pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts_xy)
        parts.append(f'<polyline points="{pts_str}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
        lx, ly = pts_xy[-1]
        parts.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="3.5" fill="{color}"/>')

    # X-axis week labels (current week in bold)
    for i, w in enumerate(window):
        x = pl + (i / (n - 1)) * cw
        lbl = "W" + w.split("-W")[-1] if "-W" in w else w[-3:]
        bold = "bold" if w == week else "normal"
        col = "#aaa" if w == week else "#555"
        parts.append(f'<text x="{x:.1f}" y="{H - 6}" fill="{col}" font-size="11" font-weight="{bold}" text-anchor="middle" font-family="monospace">{lbl}</text>')

    # Legend row above grid
    for i, (pk, color, label) in enumerate(pillars_meta):
        lx = pl + i * 125
        ly = pt - 8
        parts.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="3" fill="{color}"/>')
        parts.append(f'<text x="{lx + 6:.1f}" y="{ly + 3:.1f}" fill="{color}" font-size="11" font-family="monospace">{label}</text>')

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
        f'style="width:100%;max-width:580px;display:block;margin:10px 0;border-radius:10px">\n'
        + "\n".join(parts)
        + "\n</svg>"
    )


def _weekly_radar(recs: list[dict]) -> str:
    """Text 'radar' fallback — used only when there is a single data point (no trend yet)."""
    scores = _on_target(recs)
    out = ["| Pillar | On target | |", "| --- | --- | --- |"]
    for pk in ("bow", "sword", "brush", "arts"):
        sc = scores[pk]
        if sc is None:
            out.append(f"| {_PILLAR_LABEL[pk]} | no graded metric | {{{{{_PILLAR_COLOR[pk]}::░░░░░░░░░░░░░░░░░░░░}}}} |")
            continue
        s = int(round(sc))
        fill = round(s / 5)
        bar = "█" * fill + "░" * (20 - fill)
        out.append(f"| {_PILLAR_LABEL[pk]} | {s}% | {{{{c:{_PILLAR_COLOR[pk]}::{bar}}}}} |")
    return "\n".join(out)


def _sword_section(payload: dict, platform: str) -> str:
    rows = _security_rows(payload, platform)
    if not rows:
        return ("No security scan wired for this ecosystem yet, so no Sword signals to report. "
                "(Going forward, as scans are added the metrics here will change.)")
    return (_table(rows) + "\n\n_Point-in-time snapshot from the live runtime scan, not weekly "
            "history — weekly security history is not retained yet, so past weeks show the current "
            "values. Going forward these become per-week as snapshots accumulate._")


def _report_md(platform: str, week: str, recs: list[dict], total_all: int, payload: dict,
               all_week_scores: "dict[str, dict[str, float]] | None" = None) -> str:
    sessions = agg.r_session_count(recs) or 1
    frust = sum(agg._int_vals(recs, "frustration_signals"))
    rework = sum(agg._int_vals(recs, "rework_turns"))
    bow = [
        ("Tasks (throughput)", agg.r_count(recs)),
        ("Error rate %", agg.r_error_rate(recs)),
        ("Tool calls", agg.r_tool_volume(recs)),
        ("Tool diversity", agg.r_tool_diversity(recs)),
        ("Sessions", agg.r_session_count(recs)),
        ("Avg turns / session", agg.r_avg_session_turns(recs)),
        ("Latency P50 (ms)", agg.r_lat(50)(recs)),
        ("Latency P95 (ms)", agg.r_lat(95)(recs)),
    ]
    brush = [
        ("Total cost ($)", agg.r_total_cost(recs)),
        ("Token spend", agg.r_token_spend(recs)),
        ("Cost / task ($)", agg.r_cost_per_task(recs)),
        ("Token exec density", agg.r_token_density(recs)),
        ("Model tier mix", agg.r_model_tier_mix(recs)),
        ("Subagent spawns", agg.r_sum_field("subagent_spawns")(recs)),
    ]
    arts = [
        ("Slop density / 1k words", agg.r_slop_density(recs)),
        ("Frustration signals (total)", frust),
        ("Frustration / session", round(frust / sessions, 2)),
        ("Rework loops (total)", rework),
        ("Rework / session", round(rework / sessions, 2)),
    ]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    trend_svg = _pillar_trend_svg(week, all_week_scores or {})
    if trend_svg:
        radar_block = trend_svg
        radar_note = f"_Percent of each pillar's graded metrics on target for {platform}. This week: {_on_target_counts(recs)}. Bow=Ops · Sword=Sec · Brush=Arch · Arts=UX._"
    else:
        radar_block = _weekly_radar(recs)
        radar_note = ("_Percent of each pillar's graded metrics on target, from this week's telemetry only. Sword here is telemetry-light; the live security snapshot is below._")

    return f"""# Weekly Report — {platform} — {week}

_Generated {now}. Records this week: **{len(recs)}** (cumulative all-time for {platform}: {total_all:,})._

> Ecosystem record totals on the dashboard are **cumulative** (append-only telemetry).
> This report windows to the single ISO week so trends are real, not ever-growing sums.
> Each ecosystem spans the four pillar areas: Bow=Operations,
> Sword=Security, Brush=Architecture & Cost, Arts=Craft & UX.

## 📈 Metrics on target
{radar_block}

{radar_note}

## 🏹 Bow — Operations
{_table(bow)}

## ⚔️ Sword — Security
{_sword_section(payload, platform)}

## 🖌️ Brush — Architecture & Cost
{_table(brush)}

## 🎭 Arts — Craft & UX
{_table(arts)}
"""


def _load_payload() -> dict:
    try:
        return json.loads(agg.default_payload_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def generate(latest_only: bool = False, directory: Path | None = None) -> list[dict]:
    out_dir = Path(directory) if directory else reports_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = _load_payload()
    this_week = datetime.now(timezone.utc).strftime("%G-W%V")
    for platform in agg.list_platforms():
        recs = agg.load_records(platform)
        total = len(recs)
        by_week: dict[str, list] = defaultdict(list)
        for r in recs:
            w = iso_week(r.get("timestamp", ""))
            if w:
                by_week[w].append(r)
        # Pre-compute all weeks' on-target percentages for this platform's trend chart
        all_week_scores = _compute_week_scores(by_week)
        for week, wrecs in by_week.items():
            if latest_only and week != this_week:
                continue
            fname = f"{week}__{platform}.md"
            (out_dir / fname).write_text(
                _report_md(platform, week, wrecs, total, payload, all_week_scores),
                encoding="utf-8",
            )
    return rebuild_index(out_dir)  # always index every file on disk


def main() -> int:
    idx = generate(latest_only="--latest" in sys.argv)
    print(f"weekly_report: wrote {len(idx)} reports -> {reports_dir()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
