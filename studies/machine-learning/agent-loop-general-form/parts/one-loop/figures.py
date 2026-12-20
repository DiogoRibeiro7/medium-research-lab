"""Figures and summary numbers for an essay on the general form of AI agents.

Nothing here calls a language model or reads external data. The script runs the scripted
designs and the checks in ``loop.py``, writes every number the essay quotes to
``results/summary.json`` and draws six figures.

Run from the repository root:

    PYTHONPATH=src python studies/machine-learning/agent-loop-general-form/\
parts/one-loop/figures.py --output-dir ../agent-loop-general-form-run
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from importlib import import_module
from pathlib import Path
from typing import Any

from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

sys.path.insert(0, str(Path(__file__).resolve().parent))
loop = import_module("loop")

INK, SOFT, RULE, PAPER = "#191919", "#666666", "#d9d9d9", "#f6f6f4"
BLUE, ORANGE, AQUA, VIOLET = "#257de0", "#f47230", "#00b894", "#6a4ce2"
PALE_BLUE, PALE_ORANGE = "#cfe2f8", "#fde3d5"
AUTHOR = "Author's diagram."


def is_print(profile: FigureProfile) -> bool:
    return profile.format == "pdf"


def new_figure(profile: FigureProfile) -> Any:
    figure = import_module("matplotlib.figure")
    return figure.Figure(figsize=(profile.width_inches, profile.height_inches), facecolor="white")


def bare_axes(fig: Any, width: float, height: float) -> Any:
    ax = fig.add_axes((0.0, 0.0, 1.0, 1.0))
    ax.set_xlim(0, width)
    ax.set_ylim(0, height)
    ax.axis("off")
    return ax


def rounded(ax: Any, x: float, y: float, w: float, h: float, **style: Any) -> None:
    patches = import_module("matplotlib.patches")
    style = {"linewidth": 0.9, "edgecolor": INK, "facecolor": "white", **style}
    ax.add_patch(
        patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.9", **style)
    )


def arrow(
    ax: Any, start: tuple[float, float], end: tuple[float, float], color: str = INK, **extra: Any
) -> None:
    props = {"arrowstyle": "-|>", "color": color, "lw": 1.1, "shrinkA": 0, "shrinkB": 0}
    ax.annotate("", xy=end, xytext=start, arrowprops={**props, "mutation_scale": 9, **extra})


def title(ax: Any, profile: FigureProfile, x: float, y: float, text: str) -> None:
    if profile.show_title:
        ax.text(x, y, text, fontsize=profile.font_points + 2.5, weight="bold", color=INK, va="top")


# ---------------------------------------------------------------------------
# 1. The loop
# ---------------------------------------------------------------------------


def draw_loop(profile: FigureProfile) -> Any:
    fig = new_figure(profile)
    ax = bare_axes(fig, 100, 58)
    fs = profile.font_points
    small = fs - 1.5
    title(ax, profile, 2.5, 56.5, "One loop, one store, six functions")
    boxes = [
        ("read", "What does the\nmodel see?", "white"),
        ("propose", "Which model,\nwith which\ninstructions?", PALE_BLUE),
        ("gate", "Is this move\nopen now?", "white"),
        ("act", "What touches\nthe world?", "white"),
        ("write", "What is kept,\nand when?", "white"),
        ("halt", "Who decides\nit is over?", "white"),
    ]
    w, gap, x0, y, h = 13.4, 2.8, 2.6, 26.5, 14.5
    centres = []
    for i, (name, question, face) in enumerate(boxes):
        x = x0 + i * (w + gap)
        centres.append(x + w / 2)
        rounded(ax, x, y, w, h, facecolor=face)
        ax.text(
            x + w / 2,
            y + h - 2.6,
            name,
            ha="center",
            va="center",
            fontsize=fs + 1,
            weight="bold",
            color=INK,
            family="monospace",
        )
        ax.text(
            x + w / 2,
            y + 5.0,
            question,
            ha="center",
            va="center",
            fontsize=small,
            color=SOFT,
            linespacing=1.2,
        )
        if i:
            arrow(ax, (x - gap + 0.2, y + h / 2), (x - 0.2, y + h / 2))
    # The way back, drawn above the row.
    top = 46.2
    ax.plot([centres[5], centres[5], centres[0]], [y + h, top, top], color=INK, lw=1.1)
    arrow(ax, (centres[0], top), (centres[0], y + h + 0.2))
    ax.text(
        (centres[1] + centres[2]) / 2,
        top + 1.0,
        "not over: take another turn",
        ha="center",
        va="bottom",
        fontsize=small,
        color=SOFT,
    )
    # The world, above act.
    ax.text(
        centres[3],
        y + h + 2.6,
        "tools, people,\nother systems",
        ha="center",
        va="center",
        fontsize=small,
        color=ORANGE,
        linespacing=1.15,
    )
    # The store.
    sy, sh = 6.0, 8.0
    rounded(ax, x0, sy, 6 * w + 5 * gap, sh, facecolor=PAPER, edgecolor=SOFT)
    labels = ["task", "move", "result", "move", "result", "note", "decision", "move", "result"]
    cell = (6 * w + 5 * gap - 22.0) / len(labels)
    ax.text(
        x0 + 1.6,
        sy + sh / 2,
        "store",
        fontsize=fs + 1,
        weight="bold",
        va="center",
        color=INK,
        family="monospace",
    )
    for i, label in enumerate(labels):
        cx = x0 + 11.0 + i * cell
        rounded(ax, cx, sy + 1.9, cell - 0.9, sh - 3.8, facecolor="white", edgecolor=RULE)
        ax.text(
            cx + (cell - 0.9) / 2,
            sy + sh / 2,
            label,
            ha="center",
            va="center",
            fontsize=small - 0.5,
            color=SOFT,
        )
    ax.text(
        x0 + 11.0 + len(labels) * cell + 4.6,
        sy + sh / 2,
        "…",
        ha="center",
        va="center",
        fontsize=fs + 3,
        color=SOFT,
    )
    for i, verb in ((0, "all or part"), (2, "consults"), (5, "checks")):
        arrow(ax, (centres[i], sy + sh + 0.2), (centres[i], y - 0.2), color=BLUE)
        ax.text(centres[i] + 0.9, (sy + sh + y) / 2, verb, fontsize=small, color=SOFT, va="center")
    arrow(ax, (centres[4], y - 0.2), (centres[4], sy + sh + 0.2), color=ORANGE)
    ax.text(centres[4] + 0.9, (sy + sh + y) / 2, "adds", fontsize=small, color=SOFT, va="center")
    ax.text(
        x0,
        2.6,
        "The model is called in propose. A gate or a summary may call another one.",
        fontsize=small,
        color=SOFT,
        va="center",
    )
    return fig


# ---------------------------------------------------------------------------
# 2. Visibility matrices
# ---------------------------------------------------------------------------


def draw_visibility(profile: FigureProfile) -> Any:
    colors = import_module("matplotlib.colors")
    patches = import_module("matplotlib.patches")
    fig = new_figure(profile)
    fs = profile.font_points
    small = fs - 1.5
    if profile.show_title:
        fig.text(
            0.03,
            0.965,
            "Who reads whose work in eight team designs",
            fontsize=fs + 2.5,
            weight="bold",
            color=INK,
            va="top",
        )
    shades = ["#f0efec", "#9cc3f0", "#1c5cab"]
    cmap = colors.ListedColormap(shades)
    left, width, hgap = 0.055, 0.195, 0.045
    ratio = profile.width_inches / profile.height_inches
    bottoms = (0.515, 0.115) if profile.show_title else (0.545, 0.125)
    for k, (name, matrix) in enumerate(loop.visibility_matrices().items()):
        row, col = divmod(k, 4)
        box = (left + col * (width + hgap), bottoms[row], width, width * ratio * 0.93)
        ax = fig.add_axes(box)
        ax.imshow(matrix, cmap=cmap, vmin=0, vmax=2, aspect="auto")
        ax.set_xticks([i - 0.5 for i in range(1, 5)], minor=True)
        ax.set_yticks([i - 0.5 for i in range(1, 5)], minor=True)
        ax.grid(which="minor", color="white", lw=2)
        ax.tick_params(which="both", length=0, labelbottom=False, labelleft=False)
        for side in ax.spines.values():
            side.set_visible(False)
        ax.set_title(name, fontsize=fs - 0.5, color=INK, pad=5, loc="left")
        if col == 0:
            ax.set_ylabel("reader", fontsize=small, color=SOFT, labelpad=3)
        if row == 1:
            ax.set_xlabel("writer", fontsize=small, color=SOFT, labelpad=3)
    names = ["sees nothing", "sees a note or the final answer", "sees the full work"]
    handles = [patches.Patch(facecolor=c, label=n) for c, n in zip(shades, names, strict=True)]
    fig.legend(
        handles=handles,
        loc="lower left",
        bbox_to_anchor=(0.045, 0.0),
        ncol=3,
        frameon=False,
        fontsize=small,
        labelcolor=SOFT,
        handlelength=1.2,
    )
    return fig


# ---------------------------------------------------------------------------
# 3. Separate contexts against one context, published results
# ---------------------------------------------------------------------------


def draw_separate(profile: FigureProfile) -> Any:
    lines = import_module("matplotlib.lines")
    fig = new_figure(profile)
    fs = profile.font_points
    small = fs - 1.5
    top = 0.855 if profile.show_title else 0.93
    ax = fig.add_axes((0.34, 0.085, 0.635, top - 0.085))
    if profile.show_title:
        fig.text(
            0.025,
            0.978,
            "The same program with separate contexts and with one",
            fontsize=fs + 2.5,
            weight="bold",
            color=INK,
            va="top",
        )
    y = 0.0
    ticks: list[tuple[float, str]] = []
    previous = ""
    for bench, design, model, diff, low, high in loop.SEPARATE_MINUS_SINGLE:
        if bench != previous:
            y += 1.45 if previous else 0.0
            ax.text(
                -0.496,
                y,
                bench,
                transform=ax.get_yaxis_transform(),
                fontsize=small + 0.5,
                weight="bold",
                color=INK,
                va="center",
            )
            y += 1.0
            previous = bench
        color = BLUE if low > 0 else ORANGE if high < 0 else "#9a9a9a"
        ax.plot([low, high], [y, y], color=color, lw=2, solid_capstyle="round", zorder=2)
        ax.plot(
            [diff],
            [y],
            "o",
            color=color,
            ms=6.0 if not is_print(profile) else 3.8,
            mec="white",
            mew=1.0,
            zorder=3,
        )
        ticks.append((y, f"{design}, {model}"))
        y += 1.0
    ax.axvline(0, color=INK, lw=0.9, zorder=1)
    ax.set_ylim(y - 0.3, -0.9)
    ax.set_xlim(-18.5, 15.5)
    ax.set_yticks([t for t, _ in ticks], [label for _, label in ticks])
    ax.tick_params(axis="y", length=0, labelsize=small - 0.5, labelcolor=SOFT)
    ax.tick_params(axis="x", length=0, labelsize=small, labelcolor=SOFT)
    marks = [-15, -10, -5, 0, 5, 10, 15]
    ax.set_xticks(marks, [f"{m:+d}".replace("-", "\u2212") if m else "0" for m in marks])
    ax.grid(axis="x", color="#ececec", lw=0.8)
    ax.set_axisbelow(True)
    for side in ax.spines.values():
        side.set_visible(False)
    ax.set_xlabel("points, separate contexts minus one context", fontsize=small, color=SOFT)
    labels = ["one context better", "interval includes zero", "separate contexts better"]
    handles = [
        lines.Line2D([], [], color=c, marker="o", lw=2, ms=5, label=n)
        for c, n in zip((ORANGE, "#9a9a9a", BLUE), labels, strict=True)
    ]
    fig.legend(
        handles=handles,
        loc="upper left",
        bbox_to_anchor=(0.012, 0.935 if profile.show_title else 1.0),
        ncol=3,
        frameon=False,
        fontsize=small,
        labelcolor=SOFT,
        handlelength=1.6,
    )
    return fig


# ---------------------------------------------------------------------------
# 4. What a read costs
# ---------------------------------------------------------------------------

READ_STYLE = {
    "append everything": BLUE,
    "compact at a threshold": ORANGE,
    "keep the last turns": AQUA,
    "split across workers": VIOLET,
}


def draw_costs(profile: FigureProfile) -> Any:
    fig = new_figure(profile)
    fs = profile.font_points
    small = fs - 1.5
    costs = loop.context_costs()
    if profile.show_title:
        fig.text(
            0.025,
            0.965,
            "Four ways to read the same 200 turns",
            fontsize=fs + 2.5,
            weight="bold",
            color=INK,
            va="top",
        )
    top = 0.80 if profile.show_title else 0.90
    axes = [fig.add_axes((x, 0.135, 0.37, top - 0.135)) for x in (0.075, 0.50)]
    names = ["Tokens in the context at each turn", "Cumulative cost, fresh-token equivalents"]
    for ax, name in zip(axes, names, strict=True):
        ax.set_title(name, fontsize=fs - 0.5, color=INK, loc="left", pad=8)
        ax.grid(axis="y", color="#ececec", lw=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0, labelsize=small, labelcolor=SOFT)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(RULE)
        ax.set_xlabel("turn", fontsize=small, color=SOFT)
        ax.set_xlim(1, 200)
        ax.set_xticks([1, 50, 100, 150, 200])
    ends: list[tuple[float, str]] = []
    for name, color in READ_STYLE.items():
        lengths = costs[name]["lengths"][:200]
        turns = list(range(1, len(lengths) + 1))
        axes[0].plot(turns, [v / 1000 for v in lengths], color=color, lw=1.8)
        total, running = 0.0, []
        for value in costs[name]["cost_per_turn"][:200]:
            total += value
            running.append(total / 1e6)
        axes[1].plot(turns, running, color=color, lw=1.8)
        ends.append((running[-1], name))
    axes[0].set_yticks([0, 100, 200, 300], ["0", "100k", "200k", "300k"])
    axes[0].set_ylim(0, 320)
    axes[1].set_yticks([0, 2, 4, 6], ["0", "2M", "4M", "6M"])
    axes[1].set_ylim(0, 6.2)
    short = {
        "append everything": "append\neverything",
        "compact at a threshold": "compact",
        "keep the last turns": "keep the\nlast 20 turns",
        "split across workers": "split across\nfour workers",
    }
    places = {"compact at a threshold": 1.75, "split across workers": 0.62}
    for value, name in ends:
        at = places.get(name, value)
        axes[1].plot([201, 209], [value, at], color=READ_STYLE[name], lw=1.0, clip_on=False)
        axes[1].text(211, at, short[name], fontsize=small, color=INK, va="center", linespacing=1.1)
    return fig


# ---------------------------------------------------------------------------
# 5. Crash windows
# ---------------------------------------------------------------------------


def draw_crash(profile: FigureProfile) -> Any:
    fig = new_figure(profile)
    ax = bare_axes(fig, 100, 56)
    fs = profile.font_points
    small = fs - 1.5
    title(ax, profile, 2.5, 54.5, "What a crash does to one outside effect")
    steps = {
        "act, then write": ["act", "write result"],
        "write, then act": ["write result", "act"],
        "intent, act with key, result": ["write intent", "act with key", "write result"],
    }
    words = {0: "never sent", 1: "sent once", 2: "sent twice"}
    outcomes = loop.crash_outcomes()
    ys = [38.0, 23.5, 9.0]
    for (name, labels), y in zip(steps.items(), ys, strict=True):
        ax.text(
            2.5,
            y + 3.2,
            name.capitalize(),
            fontsize=fs - 0.3,
            color=INK,
            weight="bold",
            va="center",
        )
        ax.plot([38, 97], [y + 2.6, y + 2.6], color=RULE, lw=1.2, zorder=1)
        n = len(labels)
        span = 59 / (n + 1)
        for i, label in enumerate(labels):
            x = 38 + span * (i + 1)
            w = 13.5 if n == 2 else 10.8
            face = PALE_ORANGE if label.startswith("act") else PALE_BLUE
            rounded(ax, x - w / 2, y, w, 5.2, facecolor=face, linewidth=0.8, zorder=2)
            ax.text(
                x, y + 2.6, label, ha="center", va="center", fontsize=small, color=INK, zorder=3
            )
        for i, row in enumerate(outcomes[name]):
            x = 38 + span * (i + 0.5)
            bad = row["effects"] != 1
            color = "#c0392b" if bad else SOFT
            ax.plot(
                [x],
                [y + 2.6],
                marker="X" if bad else "x",
                color=color,
                ms=8 if bad else 6,
                mew=1.4 if not bad else 0.5,
                zorder=4,
            )
            ax.text(
                x,
                y - 2.4,
                words[row["effects"]],
                ha="center",
                va="center",
                fontsize=small,
                color=color if bad else SOFT,
                weight="bold" if bad else "normal",
            )
    ax.text(
        2.5,
        2.4,
        "Each cross is a possible crash, followed by a restart from the store.",
        fontsize=small,
        color=SOFT,
        va="center",
    )
    return fig


# ---------------------------------------------------------------------------
# 6. The catalogue as edits to one loop
# ---------------------------------------------------------------------------


def draw_catalogue(profile: FigureProfile) -> Any:
    fig = new_figure(profile)
    ax = bare_axes(fig, 100, 100)
    fs = profile.font_points
    small = fs - 1.5
    title(ax, profile, 2.5, 98.6, "Which functions each named design changes")
    xs = {slot: 43 + 10.3 * i for i, slot in enumerate(loop.SLOTS)}
    totals = {slot: sum(slot in c.changes for c in loop.CATALOGUE) for slot in loop.SLOTS}
    head = 91.0 if profile.show_title else 96.0
    for slot, x in xs.items():
        ax.text(
            x,
            head,
            slot,
            ha="center",
            va="center",
            fontsize=fs,
            weight="bold",
            color=INK,
            family="monospace",
        )
    n_groups = len({c.group for c in loop.CATALOGUE})
    step = (head - 8.0) / (len(loop.CATALOGUE) + n_groups * 1.25)
    y = head - 1.6 * step
    previous = ""
    for item in loop.CATALOGUE:
        if item.group != previous:
            y -= 0.25 * step if previous else 0.0
            ax.text(
                2.5, y, item.group, fontsize=small + 0.3, weight="bold", color=BLUE, va="center"
            )
            ax.plot([2.5, 98], [y - 0.55 * step] * 2, color=RULE, lw=0.8)
            y -= 1.05 * step
            previous = item.group
        ax.text(5.0, y, item.name, fontsize=small + 0.3, color=INK, va="center")
        for slot, x in xs.items():
            changed = slot in item.changes
            ax.plot(
                [x],
                [y],
                "o",
                ms=(8.5 if changed else 2.2) * (0.62 if is_print(profile) else 1),
                color=BLUE if changed else "#c9c9c9",
            )
        y -= step
    ax.plot([2.5, 98], [y + 0.35 * step] * 2, color=INK, lw=0.9)
    y -= 0.45 * step
    ax.text(
        5.0,
        y,
        "Designs that change it",
        fontsize=small + 0.3,
        color=INK,
        va="center",
        weight="bold",
    )
    for slot, x in xs.items():
        ax.text(
            x, y, str(totals[slot]), ha="center", va="center", fontsize=fs, color=INK, weight="bold"
        )
    return fig


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------


def summary() -> dict[str, Any]:
    """Every number the essay quotes from this study."""
    runs = {}
    for name, design in loop.DESIGNS.items():
        store = design()
        runs[name] = {"entries": len(store), "last_entry": list(store[-1])}
    costs = {
        name: {k: v for k, v in values.items() if k not in ("lengths", "cost_per_turn")}
        for name, values in loop.context_costs().items()
    }
    changes = [len(c.changes) for c in loop.CATALOGUE if c.changes]
    return {
        "designs_run_through_one_loop": runs,
        "resuming_after_every_turn_gives_the_same_store": loop.resumed_after_every_turn()
        == loop.react(),
        "random_teams": loop.compare_random_teams(),
        "assumed_sizes": {k: getattr(loop.Sizes(), k) for k in loop.Sizes.__dataclass_fields__},
        "context_costs": costs,
        "crash_outcomes": loop.crash_outcomes(),
        "separate_contexts_published_intervals": loop.classify_separate_contexts(),
        "catalogue": {
            "designs_beyond_the_plain_loop": len(changes),
            "changing_at_most_three_functions": sum(c <= 3 for c in changes),
            "changing_one_function": sum(c == 1 for c in changes),
            "designs_changing_each_function": {
                slot: sum(slot in c.changes for c in loop.CATALOGUE) for slot in loop.SLOTS
            },
            "rows": {c.name: list(c.changes) for c in loop.CATALOGUE},
        },
    }


FIGURES: tuple[tuple[FigureMetadata, Callable[[FigureProfile], Any], float], ...] = (
    (
        FigureMetadata(
            figure_id="agent-loop",
            title="One loop, one store, six functions",
            caption="The general form of an agent. A turn passes through six functions around one "
            "store of entries. Blue arrows read the store, the orange arrow adds to it.",
            alt_text="Diagram with six boxes in a row, read, propose, gate, act, write and halt, "
            "joined by arrows, with a return arrow from halt to read labelled not over, take "
            "another turn. Below them a long strip called store holds entries such as task, move, "
            "result, note and decision. Arrows go up from the store to read, gate and halt, and "
            "down from write to the store. The propose box is shaded because it holds the model.",
            source=AUTHOR,
            data_kind="theoretical",
        ),
        draw_loop,
        0.58,
    ),
    (
        FigureMetadata(
            figure_id="visibility",
            title="Who reads whose work in eight team designs",
            caption="Visibility matrices for teams of five. Rows read, columns write. A team "
            "design is a pattern of what is hidden.",
            alt_text="Eight grids of five by five squares, readers in rows and writers in columns. "
            "One agent with five roles and a group chat are completely dark, everyone sees the "
            "full work. Handoff with history is dark below the diagonal. Pipeline has light blue "
            "squares just below the diagonal. Lead and workers has light blue in the first row "
            "and first column. Debate is light blue everywhere off the diagonal. Vote has light "
            "blue only in the last row. Subscriptions has a few scattered light blue squares.",
            source=AUTHOR,
            data_kind="theoretical",
        ),
        draw_visibility,
        0.60,
    ),
    (
        FigureMetadata(
            figure_id="separate-contexts",
            title="The same program with separate contexts and with one",
            caption="Score of a multi-agent system minus the score of the same program run as "
            "turns in one context, with 95% intervals.",
            alt_text="Interval chart of 28 comparisons grouped by benchmark. On BrowseComp-Plus "
            "four of five intervals lie above zero, between about plus 3 and plus 7 points. On "
            "AutomationBench two lie below zero at minus 5.2, on BBEH two lie slightly below zero, "
            "on SWE-bench Lite one lies below zero at minus 3, and on WideSearch two lie near "
            "minus 11. The other 17 intervals include zero.",
            source="Ruiz Luyten et al. (2026), arXiv:2612.28759v1, Table 3, redrawn.",
            data_kind="empirical",
        ),
        draw_separate,
        0.98,
    ),
    (
        FigureMetadata(
            figure_id="read-costs",
            title="Four ways to read the same 200 turns",
            caption="Context length and cumulative cost of four read functions over 200 turns, "
            "computed from assumed sizes.",
            alt_text="Two line charts over 200 turns. Left, tokens in the context: appending "
            "everything rises in a straight line to about 306 thousand, compaction is a sawtooth "
            "under 100 thousand, keeping the last 20 turns is flat at 38 thousand, four workers "
            "give four short ramps to about 82 thousand. Right, cumulative cost: keeping the last "
            "20 turns ends highest at 5.6 million, appending everything ends at 3.4 million, "
            "compaction at 1.4 million and the split at 1.2 million.",
            source="Author's calculation from assumed token sizes.",
            data_kind="theoretical",
        ),
        draw_costs,
        0.52,
    ),
    (
        FigureMetadata(
            figure_id="crash-windows",
            title="What a crash does to one outside effect",
            caption="One turn with one outside effect, crashed at every possible point and "
            "restarted from the store.",
            alt_text="Three timelines. Acting and then writing the result leaves one crash point "
            "after which the effect is sent twice. Writing the result and then acting leaves one "
            "crash point after which it is never sent. Writing an intent, acting with a key and "
            "then writing the result gives one effect at every crash point.",
            source=AUTHOR,
            data_kind="theoretical",
        ),
        draw_crash,
        0.56,
    ),
    (
        FigureMetadata(
            figure_id="catalogue",
            title="Which functions each named design changes",
            caption="Twenty-two named designs written as edits to the plain loop of ReAct.",
            alt_text="Grid of 23 named agent designs in five groups against the six functions "
            "read, propose, gate, act, write and halt. A large blue dot marks a function the "
            "design changes relative to ReAct. Read is changed by 14 designs, gate and write by "
            "8 each, halt by 7, propose by 6 and act by 5. Only Voyager changes four.",
            source="Author's classification of the cited papers and documentation.",
            data_kind="theoretical",
        ),
        draw_catalogue,
        1.12,
    ),
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--no-figures", action="store_true")
    args = parser.parse_args(argv)
    results = args.output_dir / "results"
    results.mkdir(parents=True, exist_ok=True)
    (results / "summary.json").write_text(
        json.dumps(summary(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if not args.no_figures:
        figures = args.output_dir / "figures"
        figures.mkdir(exist_ok=True)
        for metadata, draw, ratio in FIGURES:
            export_pair(figures, metadata, draw, height_ratio=ratio)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
