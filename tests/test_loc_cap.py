import importlib

import pytest

from ratch.registry import discover
from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites

LocCap = importlib.import_module("ratch.checks.loc_cap").LocCap


def loc_cap_should_fail_when_a_python_file_exceeds_the_ceiling():
    ws = FakeWorkspace(files={"a.py": "x = 1\n" * 1001})

    result = LocCap().check(ws)

    assert result.state is State.FAIL


def loc_cap_should_pass_when_files_are_under_the_ceiling():
    actual_state = LocCap().check(FakeWorkspace(files={'a.py': 'x = 1\n'})).state

    expected_state = State.PASS

    assert actual_state is expected_state


def loc_cap_should_bite_its_plants_when_checked_against_its_own_fixture(tmp_path):
    check = LocCap()

    assert_bites(check, tmp_path)

    assert check.id


def loc_cap_should_be_discoverable_when_registered_as_an_entry_point():
    catalog = discover()

    loaded = catalog.get("loc-cap")

    assert loaded is LocCap


def loc_cap_should_ignore_oversize_tests_when_paths_selects_production():
    blob = "x = 1\n" * 1001
    ws = FakeWorkspace(files={"pkg/a.py": "x = 1\n", "tests/huge.py": blob})

    result = LocCap(paths=("pkg/**/*.py",)).check(ws)

    assert result.state is State.PASS


def loc_cap_should_fail_when_paths_selects_an_oversize_module():
    blob = "x = 1\n" * 1001
    ws = FakeWorkspace(files={"pkg/a.py": blob, "tests/huge.py": blob})

    result = LocCap(paths=("pkg/**/*.py",)).check(ws)

    assert result.state is State.FAIL


def loc_cap_should_pass_when_a_grandfathered_file_stays_within_its_budget():
    ws = FakeWorkspace(files={"a.py": "x = 1\n" * 4})

    result = LocCap(max_lines=2, budgets={"a.py": 5}).check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


def loc_cap_should_fail_when_a_file_exceeds_its_budget():
    ws = FakeWorkspace(files={"a.py": "x = 1\n" * 4})

    result = LocCap(max_lines=2, budgets={"a.py": 3}).check(ws)

    assert result.state is State.FAIL
    assert [f.anchor for f in result.findings] == ["over-cap"]
    assert result.findings[0].count == 4


def loc_cap_should_fail_when_a_budget_is_stale_because_the_file_is_under_max_lines():
    ws = FakeWorkspace(files={"a.py": "x = 1\n"})

    result = LocCap(max_lines=2, budgets={"a.py": 3}).check(ws)

    assert result.state is State.FAIL
    assert [f.anchor for f in result.findings] == ["stale"]


def loc_cap_should_fail_when_a_budget_names_an_unexamined_path():
    ws = FakeWorkspace(files={"a.py": "x = 1\n"})

    result = LocCap(max_lines=2, budgets={"other.py": 3}).check(ws)

    assert result.state is State.FAIL
    assert [f.anchor for f in result.findings] == ["missing"]


def loc_cap_should_raise_when_a_budget_is_below_max_lines():
    invalid_budget = {"a.py": 900}

    with pytest.raises(ValueError) as raised:
        LocCap(max_lines=1000, budgets=invalid_budget)

    assert "budgets" in str(raised.value)


def loc_cap_should_count_the_last_line_when_the_file_has_no_trailing_newline():
    ws = FakeWorkspace(files={"a.py": "x = 1\n" * 1000 + "x = 1"})

    result = LocCap(max_lines=1000).check(ws)

    assert result.state is State.FAIL
    assert [f.anchor for f in result.findings] == ["over-cap"]
    assert result.findings[0].count == 1001


def loc_cap_should_pass_when_an_unterminated_file_stays_at_the_cap():
    ws = FakeWorkspace(files={"a.py": "x = 1\n" * 999 + "x = 1"})

    result = LocCap(max_lines=1000).check(ws)

    assert result.state is State.PASS
