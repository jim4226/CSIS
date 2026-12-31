"""The input budget stays constant. The distribution changes."""

import json

import pytest

from scripts import benchmark_batch_boundaries as experiment


def test_same_budget_disjoint_inputs_same_capacities():
    groups = experiment.inputs()
    assert len(groups) == 3
    assert len({case for panel in groups.values() for case in panel}) == 3900
    for panel in groups.values():
        assert len(panel) == 1300
        assert {c for _, c in panel} == set(range(1, 26))
        assert all(n >= 0 and c > 0 for n, c in panel)


def test_oracle_rejects_oversupply_undersupply_and_noninteger_counts():
    for n, c in experiment.inputs()["original_grid"]:
        expected = len(range(0, n, c))
        assert experiment.count_is_minimal(n, c, expected)
        for wrong in (expected - 1, expected + 1, float(expected), bool(expected)):
            assert not experiment.count_is_minimal(n, c, wrong)


def test_two_implementations_pass_both_small_grids_and_then_disagree():
    report = experiment.benchmark()
    assert report["passed"]
    panels = report["panels"]
    for panel in panels.values():
        for control in ("alternate", "round_up"):
            assert panel[control]["failures"] == 0
            assert panel[control]["first_error"] is None
    assert [panel["original"]["failures"] for panel in panels.values()] == [1090, 1104, 923]
    for panel in ("original_grid", "nearby_grid"):
        for candidate in ("float_ceil", "packed_count"):
            assert panels[panel][candidate]["failures"] == 0
    assert panels["boundaries"]["float_ceil"]["failures"] == 26
    assert panels["boundaries"]["packed_count"]["failures"] == 697


def test_exact_witnesses_survive_serialization(capsys):
    assert experiment.main(["--json"]) == 0
    panels = json.loads(capsys.readouterr().out)["panels"]
    for fn, n in ((experiment.float_ceil, 2**53 + 1), (experiment.packed_count, 2**16)):
        first = panels["boundaries"][fn.__name__]["first_error"]
        assert first == {"items": str(n), "capacity": "1", "actual": str(fn(n, 1)),
                         "expected": str(n)}
        assert fn(n, 1) != n
        assert fn(n - 1, 1) == n - 1


@pytest.mark.parametrize("change", ["duplicate", "missing", "overlap", "uneven"])
def test_incomplete_experiment_returns_failure(change, monkeypatch):
    panels = experiment.inputs()
    if change == "duplicate":
        monkeypatch.setattr(experiment, "CANDIDATES", experiment.CANDIDATES + (experiment.original,))
    if change == "missing":
        monkeypatch.setattr(experiment, "CANDIDATES", experiment.CANDIDATES[1:])
    if change == "overlap":
        panels["nearby_grid"][0] = panels["original_grid"][0]
    if change == "uneven":
        panels["original_grid"].append(panels["nearby_grid"].pop())
    monkeypatch.setattr(experiment, "inputs", lambda: panels)
    assert experiment.main([]) == 1
