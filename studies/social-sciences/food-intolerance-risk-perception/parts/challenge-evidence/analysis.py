"""Recompute what published food-challenge, serology and survey aggregates support.

Every input is a published aggregate in ``config.json``. Nothing here is a
participant-level reanalysis, and the block named ``illustrations`` holds assumed
values used to show an argument, not estimates.
"""

import argparse
import json
import math
from collections.abc import Callable, Mapping, Sequence
from importlib import import_module
from pathlib import Path
from statistics import NormalDist
from typing import Any, cast

from medium_research.visualisation import (
    ExportableFigure,
    FigureMetadata,
    FigureProfile,
    export_pair,
)

NORMAL = NormalDist()
Z95 = NORMAL.inv_cdf(0.975)
INK, MUTED, GRID = "#191919", "#666666", "#DDDDDD"
BLUE, ORANGE, AQUA, CONTEXT = "#257DE0", "#F47230", "#00B894", "#C9CED3"


def share(value: object, maximum: float = 100.0) -> float:
    """Turn a published percentage into a proportion, rejecting impossible values."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError("expected a number")
    if not math.isfinite(value) or not 0 <= value <= maximum:
        raise ValueError("percentage out of range")
    return float(value) / 100


def equal_split_p_value(counts: Sequence[int]) -> float:
    """Exact multinomial P value of three counts against equal probabilities.

    Sums the probability of every split of the total that is no more probable
    than the observed one.
    """
    if len(counts) != 3 or min(counts) < 0 or sum(counts) == 0:
        raise ValueError("expected three nonnegative counts")
    n = sum(counts)

    def ways(a: int, b: int) -> int:
        return math.comb(n, a) * math.comb(n - a, b)

    observed = ways(counts[0], counts[1])
    total = sum(
        ways(a, b) for a in range(n + 1) for b in range(n - a + 1) if ways(a, b) <= observed
    )
    return float(total / 3**n)


def binomial_at_least(k: int, n: int, p: float) -> float:
    """Return P(X >= k) for a binomial count."""
    return 1 - sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k))


def wilson(k: int, n: int) -> tuple[float, float]:
    """Wilson 95% interval for a proportion."""
    p, z2 = k / n, Z95**2
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = Z95 * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return centre - half, centre + half


def better_next_week(correlation: float, one_week_in: float) -> float:
    """P(next week has fewer symptoms | this week is among the worst 1/k), no intervention.

    Weekly scores are standard normal with the given week-to-week correlation.
    Given this week at x, the next is below x with probability
    Phi(x * sqrt((1 - r) / (1 + r))), averaged here over the worst weeks by the
    midpoint rule.
    """
    if not -1 < correlation < 1 or one_week_in <= 1:
        raise ValueError("invalid correlation or trigger")
    slope = math.sqrt((1 - correlation) / (1 + correlation))
    low = NORMAL.inv_cdf(1 - 1 / one_week_in)
    steps, high = 4000, 8.0
    width = (high - low) / steps
    area = sum(
        NORMAL.pdf(x) * NORMAL.cdf(slope * x)
        for x in (low + (i + 0.5) * width for i in range(steps))
    )
    return area * width * one_week_in


def coeliac_positives(block: Mapping[str, Any], accuracy: Mapping[str, Any]) -> dict[str, float]:
    """Split the positive blood tests and check the clinic accuracy against them.

    The pooled proportions come from overlapping but different sets of studies,
    so their product is an approximation and not a reanalysis of the review.
    """
    positive = share(block["seroprevalence_pct"])
    prevalence = share(block["biopsy_confirmed_prevalence_pct"])
    never = share(block["positives_never_biopsied_pct"])
    potential = share(block["biopsied_potential_coeliac_pct"])
    sensitivity = share(accuracy["sensitivity_pct"])
    specificity = share(accuracy["specificity_pct"])
    confirmed = (1 - never) * (1 - potential)
    unconfirmed = (1 - never) * potential
    clinic_positive = sensitivity * prevalence + (1 - specificity) * (1 - prevalence)
    implied_false = (positive - sensitivity * prevalence) / (1 - prevalence)
    return {
        "confirmed_share": confirmed,
        "biopsied_not_confirmed_share": unconfirmed,
        "never_biopsied_share": never,
        "share_of_gap_never_biopsied": never / (never + unconfirmed),
        "prevalence_if_no_unbiopsied_case_pct": 100 * positive * confirmed,
        "prevalence_if_unbiopsied_like_biopsied_pct": 100 * positive * (1 - potential),
        "prevalence_if_all_unbiopsied_cases_pct": 100 * positive * (confirmed + never),
        "clinic_accuracy_predicted_positive_pct": 100 * clinic_positive,
        "clinic_accuracy_ppv": sensitivity * prevalence / clinic_positive,
        "implied_population_specificity_pct": 100 * (1 - implied_false),
        "implied_population_ppv": sensitivity * prevalence / positive,
    }


def nhanes(block: Mapping[str, Any]) -> dict[str, object]:
    """Compare weighted prevalence with the raw number of people behind it."""
    tested, avoiders = block["tested_n"], block["avoiders_n"]
    raw = [100 * k / n for k, n in zip(avoiders, tested, strict=True)]
    kim = block["kim_2016_avoidance_pct"]
    rise = kim[-1] - kim[0]
    hidden = [row[0] for row in block["measures"]["undiagnosed_coeliac"]]
    fall = hidden[0] - hidden[-1]
    return {
        "avoiders_unweighted_pct": raw,
        "unweighted_ratio": raw[-1] / raw[0],
        "weighted_ratio": kim[-1] / kim[0],
        "avoidance_rise_pp": rise,
        "undiagnosed_fall_pp": fall,
        # The published values are rounded to 0.1, so the fall is known to within 0.1.
        "largest_share_of_rise_from_undiagnosed": [(fall + e) / rise for e in (-0.1, 0.0, 0.1)],
    }


def crossovers(fructan: Mapping[str, Any], gluten: Mapping[str, Any]) -> dict[str, object]:
    """Set both crossover trials against what noise alone would produce."""
    counts = [int(fructan["highest_score_n"][k]) for k in ("gluten", "fructans", "placebo")]
    n = int(gluten["completers_n"])
    mean, sd = float(gluten["mean_difference"]), float(gluten["sd_difference"])
    tail = 1 - NORMAL.cdf(float(gluten["threshold_sds"]))
    return {
        "expected_highest_each": sum(counts) / 3,
        "equal_split_p_value": equal_split_p_value(counts),
        "gluten_minus_placebo_mean": fructan["mean_score"]["gluten"]
        - fructan["mean_score"]["placebo"],
        "mean_difference_in_sds": mean / sd,
        "share_worse_on_gluten_if_normal": NORMAL.cdf(mean / sd),
        "classification_threshold": mean + float(gluten["threshold_sds"]) * sd,
        "expected_above_threshold_if_normal": n * tail,
        "p_at_least_observed_if_normal": binomial_at_least(
            int(gluten["classified_sensitive_n"]), n, tail
        ),
    }


def factorial_effects(block: Mapping[str, Any]) -> dict[str, list[float]]:
    """Main effects and interaction of a 2x2 between-person design, from arm means and CIs."""
    arms = block["mean_vas_mm"]
    order = (
        "expected_gluten_got_gluten",
        "expected_gluten_got_none",
        "expected_none_got_gluten",
        "expected_none_got_none",
    )
    mean = [float(arms[k][0]) for k in order]
    error = [(float(arms[k][2]) - float(arms[k][1])) / (2 * Z95) for k in order]
    spread = Z95 * math.sqrt(sum(e * e for e in error))
    expectation = (mean[0] + mean[1] - mean[2] - mean[3]) / 2
    intake = (mean[0] + mean[2] - mean[1] - mean[3]) / 2
    interaction = mean[0] - mean[1] - mean[2] + mean[3]
    return {
        "expectation_mm": [expectation, expectation - spread / 2, expectation + spread / 2],
        "gluten_mm": [intake, intake - spread / 2, intake + spread / 2],
        "interaction_mm": [interaction, interaction - spread, interaction + spread],
    }


def audit_bounds(block: Mapping[str, Any]) -> dict[str, object]:
    """Bound the misinformation rate by qualification and widen the interval for clustering.

    The audit reports how many accounts were qualified and how many posts were
    classified, not the two together. The bounds are what the margins force.
    """
    per, posts, bad = block["posts_per_account"], block["posts_n"], block["misinformation_n"]
    qualified = per * block["qualified_accounts_n"]
    other = posts - qualified
    if bad + block["neutral_n"] + block["high_quality_n"] != posts:
        raise ValueError("audit classes do not add up to the sample")
    p = bad / posts
    return {
        "qualified_posts_n": qualified,
        "qualified_misinformation_min_n": max(0, bad - other),
        "qualified_misinformation_min_share": max(0, bad - other) / qualified,
        "other_misinformation_min_n": max(0, bad - qualified),
        "other_misinformation_min_share": max(0, bad - qualified) / other,
        "half_width_pp_by_icc": {
            f"{icc:.1f}": 100 * Z95 * math.sqrt(p * (1 - p) / posts * (1 + (per - 1) * icc))
            for icc in block["illustrative_icc"]
        },
    }


def illustrations(block: Mapping[str, Any]) -> dict[str, object]:
    """Evaluate the assumed scenarios named in the configuration."""
    rate = block["panel_false_positive_rate"]
    better = better_next_week(block["example_correlation"], block["example_trigger"])
    improved = block["followers_trying"] * better
    other = block["followers_trying"] - improved
    posts_good = improved * block["posting_rate_if_better"]
    posts_bad = other * block["posting_rate_if_not"]
    pairs = block["blinded_pairs"]
    return {
        "panel_any_false_positive": {
            str(k): 1 - (1 - rate) ** k for k in block["panel_sizes"]
        },
        "panel_expected_false_positives": {str(k): k * rate for k in block["panel_sizes"]},
        "better_next_week": {
            f"{r:.1f}": {str(k): better_next_week(r, k) for k in block["trigger_one_week_in"]}
            for r in block["week_to_week_correlations"]
        },
        "ineffective_diet_improved_n": improved,
        "ineffective_diet_posts": {"better": posts_good, "not_better": posts_bad},
        "ineffective_diet_positive_share_of_posts": posts_good / (posts_good + posts_bad),
        "all_pairs_right_by_guessing": 0.5**pairs,
        "all_pairs_right_by_effect_in_sds": {
            f"{d:.1f}": NORMAL.cdf(d) ** pairs for d in block["single_person_effect_sds"]
        },
    }


def summarise(config: Mapping[str, Any]) -> dict[str, object]:
    """Compute every number the study part reports."""
    review, allergy = config["challenge_review"], config["allergy_survey"]
    k, n = review["gluten_specific_n"], review["presumptive_n"]
    consistent = share(allergy["symptom_consistent_pct"])
    return {
        "coeliac": coeliac_positives(config["coeliac_positives"], config["serology_accuracy"]),
        "nhanes": nhanes(config["nhanes_cycles"]),
        "crossovers": crossovers(config["fructan_crossover"], config["gluten_crossover"]),
        "challenge_review": {"gluten_specific_share": k / n, "wilson_95": list(wilson(k, n))},
        "expectancy": factorial_effects(config["expectancy_factorial"]),
        "allergy": {
            "consistent_among_self_reported": consistent / share(allergy["self_report_pct"]),
            "physician_diagnosed_adults_pct": 100
            * consistent
            * share(allergy["physician_diagnosed_among_consistent_pct"]),
        },
        "content_audit": audit_bounds(config["content_audit"]),
        "illustrations": illustrations(config["illustrations"]),
    }


def _rounded(value: object) -> object:
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, Mapping):
        return {key: _rounded(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_rounded(item) for item in value]
    return value


def _bare(axes: Any, keep: Sequence[str] = ()) -> None:
    for side, spine in axes.spines.items():
        spine.set_visible(side in keep)
        spine.set_color(GRID)
    axes.tick_params(length=0, colors=MUTED)


def _largest_remainder(shares: Sequence[float], total: int) -> list[int]:
    raw = [s * total for s in shares]
    counts = [math.floor(r) for r in raw]
    for i in sorted(range(len(raw)), key=lambda i: counts[i] - raw[i])[: total - sum(counts)]:
        counts[i] += 1
    return counts


def write_figures(config: Mapping[str, Any], results: Mapping[str, Any], directory: Path) -> None:
    """Draw the five paired figures from the configuration and the computed results."""
    figure_module = import_module("matplotlib.figure")
    patches = import_module("matplotlib.patches")
    directory.mkdir()

    def canvas(profile: FigureProfile) -> tuple[Any, Any]:
        figure = figure_module.Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )
        return figure, figure.add_subplot(111)

    def export(
        metadata: FigureMetadata,
        body: Callable[[Any, FigureProfile], None],
        ratio: float,
    ) -> None:
        def draw(profile: FigureProfile) -> ExportableFigure:
            figure, axes = canvas(profile)
            body(axes, profile)
            if profile.show_title:
                axes.set_title(metadata.title, loc="left", color=INK, pad=12)
            return cast(ExportableFigure, figure)

        export_pair(directory, metadata, draw, height_ratio=ratio)

    coeliac = results["coeliac"]
    confirmed, unconfirmed, never = _largest_remainder(
        [
            coeliac["confirmed_share"],
            coeliac["biopsied_not_confirmed_share"],
            coeliac["never_biopsied_share"],
        ],
        100,
    )

    def positives(axes: Any, profile: FigureProfile) -> None:
        groups = (
            (confirmed, BLUE, "biopsy confirmed coeliac disease"),
            (unconfirmed, ORANGE, "biopsied, no confirming damage found"),
            (never, CONTEXT, "never had a biopsy"),
        )
        colours = [colour for count, colour, _ in groups for _ in range(count)]
        for index, colour in enumerate(colours):
            column, row = divmod(index, 5)
            axes.add_patch(
                patches.FancyBboxPatch(
                    (column + 0.08, 4 - row + 0.08), 0.84, 0.84,
                    boxstyle="round,pad=0,rounding_size=0.12", linewidth=0, facecolor=colour,
                )
            )
        for line, (count, colour, label) in enumerate(groups):
            y = -0.75 - 0.8 * line
            axes.add_patch(
                patches.Rectangle((0.08, y - 0.22), 0.44, 0.44, linewidth=0, facecolor=colour)
            )
            axes.text(0.8, y, f"{count}  {label}", va="center", color=INK)
        axes.set_xlim(0, 20)
        axes.set_ylim(-2.8, 5)
        axes.set_aspect("equal")
        axes.axis("off")

    export(
        FigureMetadata(
            figure_id="coeliac-positives",
            title="One hundred positive coeliac blood tests from population screening",
            caption=(
                "Split of 100 positive screening tests implied by the pooled proportions of "
                "Karimzadhagh et al. (2026): 36.6% of positives were never biopsied and 30.8% of "
                "those biopsied had no confirming damage. The proportions come from different "
                "sets of studies, so the split is approximate."
            ),
            alt_text=(
                f"One hundred squares: {confirmed} blue, biopsy confirmed coeliac disease; "
                f"{unconfirmed} orange, biopsied without confirming damage; {never} grey, never "
                "biopsied."
            ),
            source="Karimzadhagh et al. (2026), doi:10.1053/j.gastro.2026.07.028",
            data_kind="empirical",
        ),
        positives,
        0.46,
    )

    survey = config["nhanes_cycles"]

    def trends(axes: Any, profile: FigureProfile) -> None:
        series = (
            ("avoidance", "Gluten-free,\nno coeliac disease", ORANGE, "s", 0.06),
            ("all_coeliac", "All coeliac disease", AQUA, "o", -0.06),
            ("undiagnosed_coeliac", "Undiagnosed\ncoeliac disease", BLUE, "D", 0.0),
        )
        for key, label, colour, marker, offset in series:
            rows = survey["measures"][key]
            xs = [i + offset for i in range(len(rows))]
            ys = [row[0] for row in rows]
            axes.errorbar(
                xs, ys,
                yerr=[[y - row[1] for y, row in zip(ys, rows, strict=True)],
                      [row[2] - y for y, row in zip(ys, rows, strict=True)]],
                color=colour, marker=marker, markersize=profile.font_points * 0.7,
                markeredgecolor="white", linewidth=1.8, elinewidth=1.1, capsize=2.5,
            )
            axes.text(2.16, ys[-1], label, va="center", color=INK)
        axes.set_xticks(range(3), [c.replace("-", "\N{EN DASH}") for c in survey["cycles"]])
        axes.set_xlim(-0.2, 2.95)
        axes.set_ylim(0, 2.5)
        axes.set_ylabel("US population aged 6 and over (%)", color=MUTED)
        axes.grid(axis="y", color=GRID, linewidth=0.7)
        axes.set_axisbelow(True)
        _bare(axes, ("bottom",))

    export(
        FigureMetadata(
            figure_id="nhanes-three-measures",
            title="Gluten avoidance rose while undiagnosed coeliac disease fell",
            caption=(
                "Weighted US prevalence and 95% confidence intervals, NHANES 2009 to 2014, as "
                "published by Choung et al. (2017). Coeliac disease is defined by blood tests or "
                "a reported diagnosis, without biopsy. The surveys did not ask why people "
                "avoided gluten."
            ),
            alt_text=(
                "Three survey cycles. Gluten avoidance without coeliac disease rises from 0.5% to "
                "1.0% to 1.7%. All coeliac disease is 0.7%, 0.8% and 0.7%. Undiagnosed coeliac "
                "disease is 0.6%, 0.6% and 0.3%."
            ),
            source="Choung et al. (2017), PMC5459670",
            data_kind="empirical",
        ),
        trends,
        0.6,
    )

    highest = config["fructan_crossover"]["highest_score_n"]
    expected = results["crossovers"]["expected_highest_each"]

    def worst(axes: Any, profile: FigureProfile) -> None:
        rows = (("Fructans", "fructans"), ("Placebo", "placebo"), ("Gluten", "gluten"))
        for y, (_, key) in enumerate(rows):
            axes.barh(y, highest[key], height=0.5, color=ORANGE if key == "gluten" else CONTEXT)
            axes.text(highest[key] + 0.4, y, str(highest[key]), va="center", color=INK)
        axes.axvline(expected, color=INK, linewidth=1.1, linestyle=(0, (4, 3)))
        axes.text(expected + 0.3, -0.62, "chance alone: about 20 each", color=INK, va="center")
        axes.set_yticks(range(3), [label for label, _ in rows])
        axes.set_ylim(2.5, -0.9)
        axes.set_xlim(0, 30)
        axes.set_xticks([])
        _bare(axes)
        axes.tick_params(axis="y", colors=INK)

    export(
        FigureMetadata(
            figure_id="worst-week-counts",
            title="Which week was the worst? 59 people who believed gluten made them ill",
            caption=(
                "Number of participants with their highest overall symptom score in each of three "
                "blinded weeks, Skodje et al. (2018). If the contents of the bar made no "
                "difference, each would be the worst week for about 20 people. Exact test "
                f"against an equal split: P = {results['crossovers']['equal_split_p_value']:.2f}."
            ),
            alt_text=(
                "Bars: fructans were the worst week for 24 people, placebo for 22, gluten for 13. "
                "A dashed line marks about 20, the count expected by chance."
            ),
            source="Skodje et al. (2018), doi:10.1053/j.gastro.2017.10.040",
            data_kind="empirical",
        ),
        worst,
        0.4,
    )

    arms = config["expectancy_factorial"]["mean_vas_mm"]

    def expectancy(axes: Any, profile: FigureProfile) -> None:
        rows = (
            ("Expected gluten, ate gluten", "expected_gluten_got_gluten", ORANGE),
            ("Expected gluten, ate none", "expected_gluten_got_none", BLUE),
            ("Expected none, ate gluten", "expected_none_got_gluten", ORANGE),
            ("Expected none, ate none", "expected_none_got_none", BLUE),
        )
        heights = (0.0, 1.0, 2.5, 3.5)
        for y, (_, key, colour) in zip(heights, rows, strict=True):
            point, low, high = arms[key]
            axes.plot([low, high], [y, y], color=colour, linewidth=2, solid_capstyle="round")
            axes.plot([point], [y], marker="o", markersize=profile.font_points * 0.9,
                      color=colour, markeredgecolor="white")
            axes.text(high + 0.5, y, f"{point:.1f}", va="center", color=INK)
        axes.set_yticks(heights, [label for label, _, _ in rows])
        axes.set_ylim(4.2, -0.7)
        axes.set_xlim(0, 24)
        axes.set_xlabel("Overall gut symptoms over eight hours (mm on a 100 mm scale)", color=MUTED)
        axes.grid(axis="x", color=GRID, linewidth=0.7)
        axes.set_axisbelow(True)
        _bare(axes)
        axes.tick_params(axis="y", colors=INK)

    export(
        FigureMetadata(
            figure_id="expectancy-factorial",
            title="Gut symptoms by what people expected and what they ate",
            caption=(
                "Mean symptom score and 95% confidence interval in the four groups of de Graaf et "
                "al. (2024), 83 people with self-reported gluten sensitivity. Orange marks the "
                "groups that ate gluten, blue those that did not. Industry and public funding."
            ),
            alt_text=(
                "Four groups. Expected and ate gluten: 16.6 mm. Expected gluten, ate none: 11.7. "
                "Expected none, ate gluten: 6.9. Expected none, ate none: 7.4."
            ),
            source="de Graaf et al. (2024), doi:10.1016/S2468-1253(23)00317-5",
            data_kind="empirical",
        ),
        expectancy,
        0.46,
    )

    correlations = config["illustrations"]["week_to_week_correlations"]
    curve_k = [2 * 25 ** (i / 40) for i in range(41)]
    curves = {r: [100 * better_next_week(r, k) for k in curve_k] for r in correlations}

    def regression(axes: Any, profile: FigureProfile) -> None:
        for r, colour in zip(correlations, (ORANGE, BLUE, AQUA), strict=True):
            axes.plot(curve_k, curves[r], color=colour, linewidth=2)
            axes.text(54, curves[r][-1], f"correlation {r}", va="center", color=INK)
        axes.axhline(50, color=MUTED, linewidth=0.9, linestyle=(0, (4, 3)))
        axes.text(2, 51.2, "a coin toss", color=MUTED, va="bottom")
        axes.set_xscale("log")
        axes.set_xticks([2, 5, 10, 20, 50], ["1 in 2", "1 in 5", "1 in 10", "1 in 20", "1 in 50"])
        axes.set_xticks([], minor=True)
        axes.set_xlim(1.95, 105)
        axes.set_ylim(45, 100)
        axes.set_yticks([50, 60, 70, 80, 90, 100], [f"{y}%" for y in (50, 60, 70, 80, 90, 100)])
        axes.set_xlabel("The diet started after a week among the worst ...", color=MUTED)
        axes.set_ylabel("Chance the next week is better", color=MUTED)
        axes.grid(axis="y", color=GRID, linewidth=0.7)
        axes.set_axisbelow(True)
        _bare(axes, ("bottom",))

    export(
        FigureMetadata(
            figure_id="regression-to-the-mean",
            title="A diet that does nothing still looks good after a bad week",
            caption=(
                "Calculated, not observed. Probability that symptoms are lower in the week after "
                "a bad one when nothing has changed, for weekly scores that follow a normal "
                "distribution with three assumed week-to-week correlations."
            ),
            alt_text=(
                "Three rising curves. After a week among the worst one in ten, the chance that the "
                "next is better is 89%, 84% or 77% as the correlation between weeks goes from "
                "0.3 to 0.5 to 0.7."
            ),
            source="Calculation in this study part; no empirical data",
            data_kind="theoretical",
        ),
        regression,
        0.58,
    )


def write_outputs(config: Mapping[str, Any], output_dir: Path) -> dict[str, object]:
    """Write the results document and the figures, and return the results."""
    if config.get("schema_version") != 1:
        raise ValueError("unsupported configuration schema version")
    results = summarise(config)
    document = {
        "schema_version": 1,
        "data_kind": "published_aggregate",
        "participant_data_used": False,
        "results": _rounded(results),
        "limitations": [
            "Pooled proportions of the coeliac review come from different sets of studies.",
            "The noise benchmarks assume exchangeable weeks or normal differences.",
            "The factorial effects are approximations from rounded arm means and intervals.",
            "Audit bounds follow from published margins; no post was recoded.",
            "The illustrations use assumed values and estimate nothing.",
        ],
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "results.json").write_text(
        json.dumps(document, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    write_figures(config, results, output_dir / "figures")
    return results


def main() -> None:
    """Execute the part through the standard runner interface."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    write_outputs(json.loads(args.config.read_text(encoding="utf-8")), args.output_dir)


if __name__ == "__main__":
    main()
