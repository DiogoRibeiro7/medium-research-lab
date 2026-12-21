"""Structural checks on the general agent loop. No model is called."""

import json
import runpy
from pathlib import Path
from typing import Any

import pytest

PART = (
    Path(__file__).resolve().parents[1]
    / "studies/machine-learning/agent-loop-general-form/parts/one-loop"
)
L: dict[str, Any] = runpy.run_path(str(PART / "loop.py"))

SOLVERS = [
    "ReAct",
    "fixed workflow",
    "plan first",
    "Reflexion",
    "compaction",
    "paging memory",
    "orchestrator and workers",
]


@pytest.mark.parametrize("name", SOLVERS)
def test_designs_reach_the_answer_through_the_same_loop(name: str) -> None:
    assert L["DESIGNS"][name]()[-1] == ("finish", L["ANSWER"])


def test_reflexion_needs_its_lesson() -> None:
    assert L["reflexion"]()[1][0] == "lesson"


def test_debate_ends_on_the_round_count_with_one_answer() -> None:
    said = [body for kind, body in L["debate"]() if kind == "say"]
    assert len(said) == 9
    assert said[:3] == [12, 12, 7]
    assert said[-3:] == [12, 12, 12]


@pytest.mark.parametrize(("answer", "outcome"), [(True, "paid"), (False, "not paid")])
def test_approval_pauses_with_nothing_done_and_resumes(answer: bool, outcome: str) -> None:
    paused, resumed = L["approval"](lambda move: answer)
    assert paused[-1] == ("pending", ("pay", 100))
    assert not any(kind == "pay" for kind, _ in paused)
    assert any(kind == "pay" for kind, _ in resumed) is answer
    assert resumed[-1] == ("finish", outcome)


def test_sending_is_closed_once_untrusted_text_is_in_the_store() -> None:
    kinds = [kind for kind, _ in L["tainted_context"]()]
    assert "refused" in kinds
    assert "send" not in kinds


def test_resuming_after_every_turn_changes_nothing() -> None:
    assert L["resumed_after_every_turn"]() == L["react"]()


def test_teams_of_objects_and_one_loop_see_the_same_contexts() -> None:
    result = L["compare_random_teams"](teams=200)
    assert result["model_calls"] == 200 * 30
    assert result["mismatches"] == 0


def test_the_team_comparison_detects_a_wrong_read() -> None:
    def speaker(t: int, note: str) -> int:
        return t % 2

    hidden = [[2, 0], [0, 2]]
    notes = [[2, 1], [1, 2]]
    assert L["team_of_objects"](hidden, speaker, 6) != L["team_as_one_loop"](notes, speaker, 6)


def test_read_costs_against_closed_forms() -> None:
    s = L["Sizes"]()
    costs = L["context_costs"](s)
    everything = costs["append everything"]
    assert everything["total_tokens"] == s.turns * s.head + s.turn * s.turns * (s.turns - 1) // 2
    window = costs["keep the last turns"]
    assert window["total_tokens"] < everything["total_tokens"]
    assert window["total_cost"] > everything["total_cost"]
    assert costs["compact at a threshold"]["longest"] <= s.trigger


def test_only_the_keyed_order_survives_every_crash() -> None:
    effects = {
        name: [row["effects"] for row in rows] for name, rows in L["crash_outcomes"]().items()
    }
    assert effects["act, then write"] == [1, 2, 1]
    assert effects["write, then act"] == [1, 0, 1]
    assert effects["intent, act with key, result"] == [1, 1, 1, 1]
    assert effects["intent, act without key, result"] == [1, 1, 2, 1]


def test_published_summary_matches_the_code() -> None:
    summary = json.loads((PART / "publication/results/summary.json").read_text(encoding="utf-8"))
    counts = {slot: sum(slot in c.changes for c in L["CATALOGUE"]) for slot in L["SLOTS"]}
    assert summary["catalogue"]["designs_changing_each_function"] == counts
    assert (
        summary["separate_contexts_published_intervals"]
        == L["classify_separate_contexts"]()
        == {"total": 28, "above_zero": 4, "below_zero": 7, "across_zero": 17}
    )
