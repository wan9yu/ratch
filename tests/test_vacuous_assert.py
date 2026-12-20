import importlib

from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites

NoVacuousAssert = importlib.import_module(
    "ratch.checks.vacuous_assert"
).NoVacuousAssert


def no_vacuous_assert_should_fail_when_a_test_file_has_assert_true():
    ws = FakeWorkspace(files={"tests/t.py": "    assert True\n"})

    result = NoVacuousAssert().check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("no-vacuous-assert", "tests/t.py", "assert True")
        for f in result.findings
    )


def no_vacuous_assert_should_pass_when_assert_false_has_a_message():
    ws = FakeWorkspace(files={"tests/t.py": "assert False, \"boom\"\n"})

    result = NoVacuousAssert().check(ws)

    assert result.state is State.PASS


def no_vacuous_assert_should_pass_when_assert_uses_is_true():
    ws = FakeWorkspace(files={"tests/t.py": "assert x is True\n"})

    result = NoVacuousAssert().check(ws)

    assert result.state is State.PASS


def no_vacuous_assert_should_be_vacuous_when_no_test_file_is_present():
    ws = FakeWorkspace(files={"src/mod.py": "assert True\n"})

    result = NoVacuousAssert().check(ws)

    assert result.state is State.VACUOUS


def no_vacuous_assert_should_bite_its_plants_when_checked_against_its_own_fixture(tmp_path):
    check = NoVacuousAssert()

    assert_bites(check, tmp_path)

    assert check.id


def no_vacuous_assert_should_be_discoverable_when_registered_as_an_entry_point():
    from ratch.registry import discover

    catalog = discover()

    assert catalog.get("no-vacuous-assert") is NoVacuousAssert


def no_vacuous_assert_should_scan_only_selected_paths_when_configured():
    ws = FakeWorkspace(files={
        "tests/test_a.py": "assert True\n",
        "tests/decision_table_x.py": "assert True\n",
    })

    result = NoVacuousAssert(
        paths=("tests/decision_table_*.py",),
    ).check(ws)

    assert [f.path for f in result.findings] == ["tests/decision_table_x.py"]
