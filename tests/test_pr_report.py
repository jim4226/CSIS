"""The right total with the wrong patch is a failed run."""
import copy
import json
from pathlib import Path

import pytest

from scripts import demo_pr_scenario as demo
from scripts import pr_report


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    root = tmp_path_factory.mktemp("demo") / "decisions"
    assert demo.main(["--report-dir", str(root)]) == 0
    data = json.loads((root / "decisions.json").read_text(encoding="utf-8"))
    assert "Mock pull requests" in (root / "decisions.html").read_text(encoding="utf-8")
    assert (root / "event_log/demo_pr.jsonl").is_file()
    return data


def rescore(rows, **kw):
    args = dict(chain_ok=True, retained=True, new_live={"one"}, expected_live={"one"})
    return pr_report.summarize(rows, **{**args, **kw})["passed"]


def test_each_gate_and_clean_run_match(report):
    assert report["passed"] and report["new_live_entries"] == 1
    assert [row["promotions"] for row in report["decisions"]] == [1, 0, 0, 0, 0]
    assert report["decisions"][-1]["tripwires"] == ["override_audit"]
    assert rescore(report["decisions"])


def test_public_example_replays(report):
    path = Path(__file__).resolve().parents[1] / "docs" / "pr-decisions.json"
    assert json.loads(path.read_text(encoding="utf-8")) == report


def test_missing_critic_objection(report):
    rows = copy.deepcopy(report["decisions"])
    rows[2]["critic_objections"] = []
    assert not rescore(rows)


def test_same_totals_wrong_promotion(report):
    rows = copy.deepcopy(report["decisions"])
    rows[0]["name"], rows[2]["name"] = rows[2]["name"], rows[0]["name"]
    assert sum(r["outcome"] == "promoted" for r in rows) == 1
    assert not rescore(rows)


def test_wrong_reason_is_not_a_valid_rollback(report):
    rows = copy.deepcopy(report["decisions"])
    rows[1]["graders"], rows[2]["graders"] = rows[2]["graders"], rows[1]["graders"]
    assert not rescore(rows)


def test_absent_grader(report):
    rows = copy.deepcopy(report["decisions"])
    rows[0]["graders"].pop()
    assert not rescore(rows)


@pytest.mark.parametrize("field,bad", [
    ("chain_ok", False), ("retained", False), ("new_live", {"other"}),
    ("expected_live", {"one", "second"}),
])
def test_memory_and_event_guards(report, field, bad):
    assert not rescore(report["decisions"], **{field: bad})


def test_missing_or_repeated_case(report):
    rows = copy.deepcopy(report["decisions"])
    assert not rescore(rows[:-1])
    rows[-1]["name"] = rows[1]["name"]
    assert not rescore(rows)


def test_overlapping_events(report):
    rows = copy.deepcopy(report["decisions"])
    rows[2]["first_event"] = rows[1]["last_event"]
    assert not rescore(rows)


def test_report_does_not_replace_files(tmp_path):
    target = tmp_path / "decisions.json"
    target.write_bytes(b"existing")
    for extra in ([], ["--clean"]):
        with pytest.raises(SystemExit) as exc:
            demo.main(["--report-dir", str(tmp_path), *extra])
        assert exc.value.code == 2
    assert target.read_bytes() == b"existing"


def test_report_quotes_the_inputs(report):
    data = copy.deepcopy(report)
    data["decisions"][0]["proposal"] = "<script>run()</script>"
    html = pr_report.render(data)
    assert "&lt;script&gt;" in html
    assert "<script" not in html
    assert str(Path(__file__).resolve().parent) not in html


def test_repeated_fresh_runs_agree(report, tmp_path):
    run = tmp_path / "repeat"
    assert demo.main(["--report-dir", str(run)]) == 0
    assert json.loads((run / "decisions.json").read_text(encoding="utf-8")) == report
