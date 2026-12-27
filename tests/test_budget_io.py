"""A temporary Windows share lock must not erase or double-count spend."""
from pathlib import Path
from unittest.mock import patch

import pytest

from csis.budget import BudgetTracker


def sharing_error(code):
    exc = PermissionError("file busy")
    exc.winerror = code
    return exc


@pytest.mark.parametrize("code", [5, 32, 33])
def test_transient_replace_records_once(tmp_path, monkeypatch, code):
    from csis import budget

    path = tmp_path / "budget.json"
    tracker = BudgetTracker(path, max_cost_per_day_usd=1)
    tracker.record("mock-opus", 8)
    original = budget.os.replace
    attempts = []

    def replace(src, dst):
        attempts.append(src)
        if len(attempts) < 3:
            raise sharing_error(code)
        original(src, dst)

    with monkeypatch.context() as m:
        m.setattr(budget.os, "replace", replace)
        tracker.record("mock-opus", 8)
    assert len(attempts) == 3 and len(set(attempts)) == 1
    assert BudgetTracker(path).today_calls() == 2
    assert not list(tmp_path.glob("*.tmp"))


def test_failed_read_never_quarantines_a_valid_ledger(tmp_path):
    path = tmp_path / "budget.json"
    tracker = BudgetTracker(path, max_cost_per_day_usd=1)
    tracker.record("mock-opus", 4)
    original = path.read_bytes()
    with patch.object(Path, "read_text", side_effect=sharing_error(32)) as busy:
        with pytest.raises(PermissionError):
            tracker.record("mock-opus", 8)
    assert 1 < busy.call_count <= 6
    assert path.read_bytes() == original
    assert not list(tmp_path.glob("*.corrupt.*"))


@pytest.mark.parametrize("code", [None, 5])
def test_permanent_error_preserves_previous_file_and_removes_temp(tmp_path, code):
    path = tmp_path / "budget.json"
    tracker = BudgetTracker(path)
    tracker.record("mock-opus", 4)
    original = path.read_bytes()
    with patch("csis.budget.os.replace", side_effect=sharing_error(code)) as busy:
        with pytest.raises(PermissionError):
            tracker.record("mock-opus", 4)
    if code is None:
        assert busy.call_count == 1
    else:
        assert 1 < busy.call_count <= 6
    assert path.read_bytes() == original
    assert not list(tmp_path.glob("*.tmp"))
