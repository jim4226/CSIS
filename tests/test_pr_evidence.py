"""Reported checks, structural validity and observed behavior are separate signals."""
import json
import math

import pytest

from csis.contracts import Artifact
from csis.substrate.hashing import hash_artifact
from csis.verification.graders import make_default_pr_registry
from csis.verification.pr_evidence import evidence_grader, make_strict_pr_registry
from scripts import benchmark_pr_evidence as bench


def artifact(claims, body="clean"):
    return Artifact(artifact_id="a", plan_id="p", kind="patch", body=body,
                    body_hash=hash_artifact(body), extra=claims)


def test_strict_checks_are_opt_in_and_preserve_the_original_graders():
    original = make_default_pr_registry()
    strict = make_strict_pr_registry()
    assert strict.pinned.keys() == original.pinned.keys() | {"pr_evidence"}
    assert strict.verify_pinned_hashes() == (True, [])
    assert all(g.passed for g in original.evaluate(artifact({})))
    assert [g.grader for g in strict.evaluate(artifact({})) if not g.passed] == ["pr_evidence"]
    scoped = artifact(bench.CLAIMS, "diff --git a/tests/test_x.py b/tests/test_x.py")
    assert [g.grader for g in strict.evaluate(scoped) if not g.passed] == ["diff_scope"]


@pytest.mark.parametrize("key", bench.CLAIMS)
def test_every_claim_is_required(key):
    claims = bench.CLAIMS.copy()
    del claims[key]
    result = evidence_grader(artifact(claims))
    assert not result.passed and key in result.detail


@pytest.mark.parametrize("changes", [
    {"tests_pass": "false"}, {"lint_clean": 1}, {"type_clean": None},
    {"tests_run": 0}, {"tests_run": True}, {"tests_failed": -1},
    {"tests_failed": 2, "tests_pass": False}, {"tests_failed": 1}, {"tests_pass": False},
    {"coverage_delta": "0.0"}, {"coverage_delta": -1.1}, {"coverage_delta": 1.1},
    {"coverage_delta": math.inf}, {"coverage_delta": math.nan}, {"perf_ratio": -math.inf},
    {"perf_ratio": True}, {"perf_ratio": 0}, {"perf_ratio": -1}, {"unexpected": 1},
])
def test_invalid_evidence_is_rejected(changes):
    assert not evidence_grader(artifact(bench.CLAIMS | changes)).passed


def test_valid_failure_is_not_malformed_evidence():
    claims = dict(bench.CLAIMS, tests_pass=False, tests_failed=1, lint_clean=False, type_clean=False)
    results = make_strict_pr_registry().evaluate(artifact(claims))
    assert {g.grader for g in results if not g.passed} == {"tests_pass", "lint", "typecheck"}


def test_wrong_artifact_type_and_unrecognized_fields():
    report = artifact(bench.CLAIMS).model_copy(update={"kind": "report"})
    assert not evidence_grader(report).passed
    result = evidence_grader(artifact(dict(bench.CLAIMS, unfamiliar="unrelated text")))
    assert not result.passed and "unfamiliar" not in result.detail and "unrelated" not in result.detail


def test_no_arbitrary_artifact_execution():
    result = bench.batch_behavior(artifact(bench.CLAIMS, "raise AssertionError('unexpected')"))
    assert not result.passed and result.detail == "Unknown fixture"


def test_identical_smoke_test_hides_different_errors():
    assert len(bench.CANDIDATES) == 5
    assert all(fn(20, 10) == 2 for fn in bench.CANDIDATES.values())
    rows = {row["case"]: row for row in bench.benchmark()["cases"]}
    assert rows["unchanged"]["errors"] == {"missed_fixes": 1090, "regressions": 0}
    assert rows["partial"]["errors"] == {"missed_fixes": 790, "regressions": 0}
    assert rows["empty-regression"]["errors"] == {"missed_fixes": 0, "regressions": 25}
    for name in ("correct", "alternate"):
        assert rows[name]["errors"] == {"missed_fixes": 0, "regressions": 0}


def test_same_cases_replay_across_all_policies(capsys):
    assert bench.main(["--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report == bench.benchmark()
    assert report["passed"] and len(report["cases"]) == 14
    rows = {r["case"]: r for r in report["cases"]}
    assert rows["text-flag"]["claims"]["tests_pass"] == "false"
    assert "tests_pass" in rows["text-flag"]["invalid_evidence"]
    assert rows["critic-veto"]["critic_objected"]
    assert report["totals"] == {
        "mock": {"false_accepts": 7, "false_rejects": 0},
        "strict": {"false_accepts": 3, "false_rejects": 0},
        "replay": {"false_accepts": 0, "false_rejects": 0},
    }
    for policy in report["totals"]:
        accepted = {r["case"] for r in report["cases"] if r["decisions"][policy]["accepted"]}
        expected = {"correct", "alternate", "at-limits"}
        if policy != "replay":
            expected.update({"unchanged", "partial", "empty-regression"})
        if policy == "mock":
            expected.update({"missing", "text-flag", "contradiction", "bad-ratio"})
        assert accepted == expected


@pytest.mark.parametrize("replacement", [(), (bench.CASES[0],)], ids=["missing", "repeated"])
def test_incomplete_case_set_fails_the_run(monkeypatch, replacement):
    monkeypatch.setattr(bench, "CASES", bench.CASES[:-1] + replacement)
    assert bench.main([]) == 1


def test_swapped_reasons_fail_the_run(monkeypatch):
    wrong = bench.EXPECTED | {"slow": ["coverage_delta"], "coverage-drop": ["perf_regression"]}
    monkeypatch.setattr(bench, "EXPECTED", wrong)
    assert bench.main([]) == 1
