"""Publication figures drawn only from the aggregate attendance summary.

Reads the JSON written by analysis.py and the coverage receipt in
source-evidence.json. Never reads match-level provider data, so the figures
carry no raw attendance records.

    python figures.py --summary /path/to/attendance-summary.json --output /path/to/new-dir
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from importlib import import_module
from pathlib import Path
from typing import Any

from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

STUDY = Path(__file__).resolve().parent
EVIDENCE = STUDY / "source-evidence.json"
CLUBS = ("Benfica", "Porto", "Sporting")
# Validated categorical slots 1-3 (all-pairs safe for three series); text stays in text inks.
COLOURS = {"Porto": "#257de0", "Benfica": "#f47230", "Sporting": "#00b894"}
NEUTRAL = "#b8b8b8"
RECORDED = "#5c5c5c"
MISSING = "#d9d9d9"
TEXT = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e6e6e6"
SOURCE = (
    "Source: transfermarkt-datasets (derived from Transfermarkt), snapshot of 6 July 2026. "
    "Author's calculations."
)
FULL_SEASON = 15


def season_label(start: int) -> str:
    """2016 -> 2016/17."""
    return f"{start}/{(start + 1) % 100:02d}"


def load_summary(path: Path) -> dict[str, Any]:
    """Accept only the aggregate schema written by analysis.py."""
    summary: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    evidence = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    if summary.get("schema_version") != 1:
        raise ValueError("Unexpected summary schema")
    if summary.get("source_sha256") != evidence["source_sha256"]:
        raise ValueError("Summary was not produced from the pinned source")
    for key in ("primary", "sensitivity_excluding_2021", "by_season"):
        if key not in summary:
            raise ValueError(f"Summary lacks {key}")
    return summary


def new_figure(profile: FigureProfile) -> Any:
    """A headless Matplotlib figure (no pyplot global state)."""
    figure_module = import_module("matplotlib.figure")
    return figure_module.Figure(
        figsize=(profile.width_inches, profile.height_inches),
        dpi=profile.dpi,
        layout="constrained",
    )


def tidy(axes: Any) -> None:
    """Recessive chrome: light horizontal grid, no top/right spines."""
    axes.spines[["top", "right"]].set_visible(False)
    axes.spines[["left", "bottom"]].set_color(TEXT_SECONDARY)
    axes.tick_params(colors=TEXT_SECONDARY)
    axes.yaxis.grid(True, color=GRID, linewidth=0.8)
    axes.set_axisbelow(True)


def thousands(axes: Any) -> None:
    """Format the y axis with thousands separators."""
    ticker = import_module("matplotlib.ticker")
    axes.yaxis.set_major_formatter(ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))


def finish(figure: Any, profile: FigureProfile, title: str) -> Any:
    """Title only on the Medium version; the print caption carries it otherwise."""
    if profile.show_title:
        figure.suptitle(title, color=TEXT, x=0.01, ha="left", fontweight="bold")
    return figure


def seasons_of(summary: dict[str, Any]) -> list[dict[str, Any]]:
    """Season summaries in order, each with one season."""
    rows = summary["by_season"]
    if any(len(row["seasons"]) != 1 for row in rows):
        raise ValueError("by_season must hold one season per entry")
    return sorted(rows, key=lambda row: row["seasons"][0])


def figure_coverage(output: Path) -> None:
    """Reported and missing attendance by season, from the coverage receipt."""
    evidence = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    seasons = evidence["seasons"]
    labels = [season_label(s["season_start"]) for s in seasons]
    reported = [s["positive_attendance"] + s["zero_attendance"] for s in seasons]
    missing = [s["missing_attendance"] for s in seasons]
    title = "Attendance is recorded for almost every match except in 2019/20 and 2020/21"
    meta = FigureMetadata(
        figure_id="attendance-coverage",
        title=title,
        caption=(
            "Primeira Liga regular-season matches by season, split into matches with a "
            "recorded attendance and matches where the field is empty. Every season has "
            "306 matches. " + SOURCE
        ),
        alt_text=(
            "Stacked bars for ten seasons, each 306 matches tall. All are fully recorded "
            "except 2019/20, with 90 missing, and 2020/21, with 301 missing."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        x = range(len(labels))
        axes.bar(x, reported, color=RECORDED, width=0.7, label="Attendance recorded")
        axes.bar(
            x, missing, bottom=reported, color=MISSING, width=0.7,
            edgecolor="white", linewidth=1.5, label="Attendance missing",
        )
        for i, gap in enumerate(missing):
            if gap > 5:
                axes.text(
                    i, reported[i] + gap / 2, f"{gap}", ha="center", va="center",
                    color=TEXT, fontsize=profile.font_points - 1,
                )
        axes.set_xticks(list(x), labels, rotation=45, ha="right")
        axes.set_ylabel("Matches")
        axes.set_ylim(0, 330)
        tidy(axes)
        axes.legend(frameon=False, loc="upper left", ncols=2, bbox_to_anchor=(0, 1.08))
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.55)


def figure_seasonal_means(summary: dict[str, Any], output: Path) -> None:
    """Mean attendance at the same hosts by visitor and season."""
    rows = [r for r in seasons_of(summary) if r["matched_host_seasons"] == FULL_SEASON]
    starts = [r["seasons"][0] for r in rows]
    title = "Mean attendance at the same fifteen hosts, by visiting club"
    meta = FigureMetadata(
        figure_id="seasonal-means",
        title=title,
        caption=(
            "Mean recorded attendance when each club visited the same fifteen home clubs "
            "in a season (all fixtures except the matches among the three). Seasons "
            "without fifteen complete comparisons (2019/20 and 2020/21) are left out. "
            + SOURCE
        ),
        alt_text=(
            "Three lines for Benfica, Porto and Sporting across eight seasons with a gap "
            "for 2019/20 and 2020/21. Benfica is highest in most seasons, Porto is "
            "highest in 2021/22 and Sporting in 2024/25, and Benfica and Porto are "
            "almost level in 2025/26."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        for club in CLUBS:
            means = [r["clubs"][club]["mean"] for r in rows]
            before = [(s, m) for s, m in zip(starts, means, strict=True) if s < 2019]
            after = [(s, m) for s, m in zip(starts, means, strict=True) if s > 2020]
            for segment in (before, after):
                axes.plot(
                    [s for s, _ in segment], [m for _, m in segment],
                    color=COLOURS[club], linewidth=2, marker="o", markersize=6,
                    markeredgecolor="white", markeredgewidth=1.2,
                    label=club if segment is before else None,
                )
        axes.axvspan(2018.5, 2020.5, color="#f3f3f3", zorder=0)
        axes.text(
            2019.5, 0.04, "Not comparable:\npandemic seasons", transform=axes.get_xaxis_transform(),
            ha="center", va="bottom", color=TEXT_SECONDARY, fontsize=profile.font_points - 1,
        )
        axes.set_xticks(list(range(2016, 2026)), [season_label(s) for s in range(2016, 2026)],
                        rotation=45, ha="right")
        axes.set_xlim(2015.6, 2025.4)
        axes.set_ylabel("Mean attendance per match")
        thousands(axes)
        tidy(axes)
        axes.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.0), ncols=3)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.6)


def figure_paired_outcomes(summary: dict[str, Any], output: Path) -> None:
    """Who drew the larger crowd at the same host and season, pair by pair."""
    primary = summary["primary"]
    pairs = primary["pairwise"]
    n = primary["matched_host_seasons"]
    title = f"Head to head at the same ground: {n} host-seasons, 2016/17 to 2025/26"
    meta = FigureMetadata(
        figure_id="paired-outcomes",
        title=title,
        caption=(
            f"For each pair of visitors, the number of the {n} matched host-seasons in "
            "the eight primary seasons (2016/17 to 2018/19 and 2021/22 to 2025/26) in "
            "which each club's visit recorded the larger crowd, and the ties. " + SOURCE
        ),
        alt_text=(
            "Three horizontal bars split by outcome. Benfica against Porto: 80 Benfica, "
            "1 tie, 39 Porto. Benfica against Sporting: 89, 2, 29. Porto against "
            "Sporting: 70, 0, 50."
            if [(p["first_higher"], p["ties"], p["second_higher"]) for p in pairs]
            == [(80, 1, 39), (89, 2, 29), (70, 0, 50)]
            else "Three horizontal bars giving, for each pair of visitors, how often "
            "each recorded the larger crowd at the same host and season."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        for row, pair in enumerate(reversed(pairs)):
            first, second = pair["first"], pair["second"]
            parts = [
                (pair["first_higher"], COLOURS[first], f"{first} {pair['first_higher']}"),
                (pair["ties"], NEUTRAL, ""),
                (pair["second_higher"], COLOURS[second], f"{second} {pair['second_higher']}"),
            ]
            left = 0
            for width, colour, label in parts:
                if width:
                    axes.barh(row, width, left=left, color=colour, height=0.55,
                              edgecolor="white", linewidth=2)
                if label and width >= 12:
                    axes.text(left + 1.5, row, label, va="center", ha="left",
                              color=TEXT, fontsize=profile.font_points)
                left += width
            if pair["ties"]:
                axes.text(n + 1, row, f"{pair['ties']} tied", va="center",
                          color=TEXT_SECONDARY, fontsize=profile.font_points - 1)
        axes.set_yticks(
            range(len(pairs)),
            [f"{p['first']} v {p['second']}" for p in reversed(pairs)],
        )
        axes.axvline(n / 2, color=TEXT_SECONDARY, linewidth=0.8, linestyle=(0, (3, 3)))
        axes.set_xlim(0, n + 14)
        axes.set_xticks([0, n // 4, n // 2, 3 * n // 4, n])
        axes.set_xlabel("Host-seasons (dashed line: half)")
        axes.spines[["top", "right"]].set_visible(False)
        axes.spines[["left", "bottom"]].set_color(TEXT_SECONDARY)
        axes.tick_params(colors=TEXT_SECONDARY)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.42)


def figure_gap_by_season(summary: dict[str, Any], output: Path) -> None:
    """Benfica minus each rival, mean paired difference per full season."""
    rows = [r for r in seasons_of(summary) if r["matched_host_seasons"] == FULL_SEASON]
    labels = [season_label(r["seasons"][0]) for r in rows]

    def gap(row: dict[str, Any], rival: str) -> float:
        for pair in row["pairwise"]:
            if pair["first"] == "Benfica" and pair["second"] == rival:
                return float(pair["mean_difference"])
        raise ValueError("Missing Benfica pair")

    title = "Benfica's lead at the same hosts, season by season"
    meta = FigureMetadata(
        figure_id="benfica-gap-by-season",
        title=title,
        caption=(
            "Mean difference per host between the attendance when Benfica visited and "
            "the attendance when Porto or Sporting visited the same club in the same "
            "season. Below zero, the rival drew more on average. Seasons without fifteen "
            "complete comparisons are left out. " + SOURCE
        ),
        alt_text=(
            "Paired bars for eight seasons. Benfica's lead over both rivals is positive in "
            "most seasons, negative against Porto in 2021/22, negative against Sporting "
            "in 2024/25, and close to zero against Porto in 2025/26."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        x = list(range(len(rows)))
        width = 0.36
        for offset, rival in ((-width / 2, "Porto"), (width / 2, "Sporting")):
            values = [gap(r, rival) for r in rows]
            axes.bar([i + offset for i in x], values, width=width - 0.04,
                     color=COLOURS[rival], label=f"Benfica minus {rival}")
        axes.axhline(0, color=TEXT, linewidth=0.9)
        axes.set_xticks(x, labels, rotation=45, ha="right")
        axes.set_ylabel("Spectators per match")
        thousands(axes)
        tidy(axes)
        axes.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.0), ncols=2)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.55)


def figure_increments(summary: dict[str, Any], output: Path) -> None:
    """Crowd above the host's own ordinary gate: pooled and by season."""
    primary = summary["primary"]
    n_base = primary["baseline_complete_host_seasons"]
    rows = [
        r for r in seasons_of(summary)
        if r["matched_host_seasons"] == FULL_SEASON and r["baseline_complete_host_seasons"]
    ]
    title = "How far above the host's ordinary crowd each visit was"
    meta = FigureMetadata(
        figure_id="increment-over-ordinary",
        title=title,
        caption=(
            "Attendance when each club visited minus the mean attendance at the same "
            "host's fourteen home matches against the other visitors in that season. "
            f"Left: the eight primary seasons pooled ({n_base} host-seasons with every "
            "match recorded). Right: by season. A descriptive contrast, not a causal "
            "effect. " + SOURCE
        ),
        alt_text=(
            "Left, three bars for the pooled increment: about 5,000 for Benfica, 4,000 "
            "for Porto and 3,500 for Sporting. Right, three lines by season, all well "
            "above zero in every season."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        pooled_axes, season_axes = figure.subplots(
            1, 2, gridspec_kw={"width_ratios": [1, 2.4]}, sharey=True
        )
        pooled = [primary["clubs"][c]["mean_increment_above_other_visitors"] for c in CLUBS]
        pooled_axes.bar(range(3), pooled, color=[COLOURS[c] for c in CLUBS], width=0.62)
        for i, value in enumerate(pooled):
            pooled_axes.text(i, value + 80, f"{value:,.0f}", ha="center", va="bottom",
                             color=TEXT, fontsize=profile.font_points - 1)
        pooled_axes.set_xticks(range(3), CLUBS)
        pooled_axes.set_ylabel("Extra spectators per match")
        pooled_axes.set_title("Pooled", color=TEXT_SECONDARY, loc="left")
        thousands(pooled_axes)
        tidy(pooled_axes)
        starts = [r["seasons"][0] for r in rows]
        for club in CLUBS:
            values = [r["clubs"][club]["mean_increment_above_other_visitors"] for r in rows]
            for segment in (
                [(s, v) for s, v in zip(starts, values, strict=True) if s < 2019],
                [(s, v) for s, v in zip(starts, values, strict=True) if s > 2020],
            ):
                season_axes.plot(
                    [s for s, _ in segment], [v for _, v in segment], color=COLOURS[club],
                    linewidth=2, marker="o", markersize=5, markeredgecolor="white",
                    markeredgewidth=1.0, label=club if segment[0][0] < 2019 else None,
                )
        season_axes.axvspan(2018.5, 2020.5, color="#f3f3f3", zorder=0)
        season_axes.set_xticks(list(range(2016, 2026)),
                               [season_label(s) for s in range(2016, 2026)],
                               rotation=45, ha="right")
        season_axes.set_xlim(2015.6, 2025.4)
        season_axes.set_title("By season", color=TEXT_SECONDARY, loc="left")
        season_axes.legend(frameon=False, loc="lower right", ncols=3)
        tidy(season_axes)
        season_axes.set_ylim(bottom=0)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.5)


def main(argv: Sequence[str] | None = None) -> int:
    """Write every figure into a new output directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    summary = load_summary(args.summary)
    args.output.mkdir(parents=False, exist_ok=False)
    figure_coverage(args.output)
    figure_seasonal_means(summary, args.output)
    figure_paired_outcomes(summary, args.output)
    figure_gap_by_season(summary, args.output)
    figure_increments(summary, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
