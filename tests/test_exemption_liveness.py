import datetime

import pytest

from ratch.checks.bdd_conventions import BddTestConventions
from ratch.checks.confined_import import ConfinedImport
from ratch.checks.exemption_liveness import ExemptionLiveness
from ratch.checks.first_person import NoFirstPerson
from ratch.checks.forbidden_literal import NoForbiddenLiteral
from ratch.checks.hash_named_test import NoHashNamedTest
from ratch.checks.internal_refs import NoInternalRefs
from ratch.checks.repo_root_ssot import RepoRootSSot
from ratch.checks.skipped_tests import NoSkippedTests
from ratch.checks.todo_issue import TodoHasIssueRef
from ratch.checks.vacuous_assert import NoVacuousAssert
from ratch.registry import discover
from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites


def _manifest_exclude(glob):
    return (
        "from ratch.checks.first_person import NoFirstPerson\n"
        f"CHECKS = [NoFirstPerson(exclude_paths=({glob!r},))]\n"
    )


def _manifest_confined(glob):
    return (
        "from ratch.checks.confined_import import ConfinedImport\n"
        "CHECKS = [ConfinedImport(names=('os',), "
        f"allow_paths=({glob!r},))]\n"
    )


def exemption_liveness_should_fail_when_an_exclude_glob_matches_no_tracked_path():
    ws = FakeWorkspace(files={
        "ratch_checks.py": _manifest_exclude("missing/**"),
        "README.md": "The ratchet turns one way.\n",
    })

    result = ExemptionLiveness().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].identity == (
        "exemption-liveness", "no-first-person",
        "exclude_paths:missing/**",
    )


def exemption_liveness_should_fail_when_an_allow_paths_glob_matches_no_tracked_path():
    ws = FakeWorkspace(files={
        "ratch_checks.py": _manifest_confined("missing/**"),
        "app.py": "x = 1\n",
    })

    result = ExemptionLiveness().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].identity == (
        "exemption-liveness", "confined-import",
        "allow_paths:missing/**",
    )


def exemption_liveness_should_fail_when_an_attr_allow_paths_glob_is_stale():
    manifest = (
        "from ratch.checks.confined_import import ConfinedImport\n"
        "CHECKS = [ConfinedImport(attrs=('os.getenv',), "
        "allow_paths=('pkg/**',), attr_allow_paths=('gone/**',))]\n"
    )
    ws = FakeWorkspace(files={
        "ratch_checks.py": manifest,
        "pkg/a.py": "x = 1\n",
    })

    result = ExemptionLiveness().check(ws)

    assert result.state is State.FAIL
    assert [f.anchor for f in result.findings] == [
        "attr_allow_paths:gone/**",
    ]


def exemption_liveness_should_pass_when_an_exclude_glob_matches_a_tracked_path():
    ws = FakeWorkspace(files={
        "ratch_checks.py": _manifest_exclude("docs/**"),
        "README.md": "The ratchet turns one way.\n",
        "docs/a.md": "The ratchet turns one way.\n",
    })

    result = ExemptionLiveness().check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


def exemption_liveness_should_be_not_applicable_when_no_exemption_is_configured():
    manifest = (
        "from ratch.checks.first_person import NoFirstPerson\n"
        "CHECKS = [NoFirstPerson()]\n"
    )
    ws = FakeWorkspace(files={
        "ratch_checks.py": manifest,
        "README.md": "The ratchet turns one way.\n",
    })

    result = ExemptionLiveness().check(ws)

    assert result.state is State.NOT_APPLICABLE
    assert result.examined_n == 0


def exemption_liveness_should_be_vacuous_when_the_manifest_is_absent():
    ws = FakeWorkspace(files={"README.md": "The ratchet turns one way.\n"})

    result = ExemptionLiveness().check(ws)

    assert result.state is State.VACUOUS
    assert result.examined_n == 0


def exemption_liveness_should_error_when_the_manifest_is_unparseable():
    ws = FakeWorkspace(files={"ratch_checks.py": "def broken(:\n"})

    result = ExemptionLiveness().check(ws)

    assert result.state is State.ERROR
    assert "SyntaxError" in result.diagnostic


def exemption_liveness_should_error_when_the_manifest_has_no_checks():
    ws = FakeWorkspace(files={"ratch_checks.py": "VALUE = 1\n"})

    result = ExemptionLiveness().check(ws)

    assert result.state is State.ERROR
    assert "CHECKS" in result.diagnostic


def exemption_liveness_should_label_duplicate_ids_with_an_index_when_both_are_stale():
    manifest = (
        "from ratch.checks.first_person import NoFirstPerson\n"
        "CHECKS = [NoFirstPerson(exclude_paths=('missing/**',)), "
        "NoFirstPerson(exclude_paths=('gone/**',))]\n"
    )
    ws = FakeWorkspace(files={
        "ratch_checks.py": manifest,
        "README.md": "The ratchet turns one way.\n",
    })

    result = ExemptionLiveness().check(ws)

    assert [f.path for f in result.findings] == [
        "no-first-person#1", "no-first-person#2",
    ]
    assert [f.anchor for f in result.findings] == [
        "exclude_paths:missing/**", "exclude_paths:gone/**",
    ]


def exemption_liveness_should_ignore_a_check_when_it_has_no_exemptions_hook():
    manifest = (
        "from ratch.checks.conflict_markers import NoConflictMarkers\n"
        "CHECKS = [NoConflictMarkers()]\n"
    )
    ws = FakeWorkspace(files={
        "ratch_checks.py": manifest,
        "README.md": "x\n",
    })

    result = ExemptionLiveness().check(ws)

    assert result.state is State.NOT_APPLICABLE


def exemption_hooks_should_expose_configured_path_exclusions_when_present():
    checks = [
        (NoFirstPerson(exclude_paths=("docs/**",)),
         [("exclude_paths", "docs/**")]),
        (NoForbiddenLiteral(patterns=("x",), exclude_paths=("docs/**",)),
         [("exclude_paths", "docs/**")]),
        (BddTestConventions(exclude_paths=("tests/h/**",)),
         [("exclude_paths", "tests/h/**")]),
        (TodoHasIssueRef(exclude_paths=("docs/**",)),
         [("exclude_paths", "docs/**")]),
        (NoInternalRefs(needles=("x",), exclude_paths=("docs/**",)),
         [("exclude_paths", "docs/**")]),
        (NoSkippedTests(exclude_paths=("tests/h/**",)),
         [("exclude_paths", "tests/h/**")]),
        (NoVacuousAssert(exclude_paths=("tests/h/**",)),
         [("exclude_paths", "tests/h/**")]),
        (NoHashNamedTest(exclude_paths=("tests/h/**",)),
         [("exclude_paths", "tests/h/**")]),
        (RepoRootSSot(exclude_paths=("tests/a/**",)),
         [("exclude_paths", "tests/a/**")]),
        (ConfinedImport(names=("os",), allow_paths=("pkg/**",)),
         [("allow_paths", "pkg/**")]),
        (ConfinedImport(
            attrs=("os.getenv",), allow_paths=("pkg/**",),
            attr_allow_paths=("pkg/**",),
         ), [("allow_paths", "pkg/**"),
             ("attr_allow_paths", "pkg/**")]),
    ]
    actual = [list(check.exemptions()) for check, _ in checks]

    expected = [pairs for _, pairs in checks]

    assert actual == expected


def exemption_liveness_should_raise_when_min_surface_is_below_one():
    floor = 0

    with pytest.raises(ValueError) as raised:
        ExemptionLiveness(min_surface=floor)

    assert "min_surface" in str(raised.value)


def exemption_liveness_should_bite_its_plants_when_checked_against_its_own_fixture(tmp_path):
    check = ExemptionLiveness()

    assert_bites(check, tmp_path)

    assert check.id


def exemption_liveness_should_be_discoverable_when_registered_as_an_entry_point():
    catalog = discover()

    loaded = catalog.get("exemption-liveness")

    assert loaded is ExemptionLiveness


def _manifest_hook(body):
    return (
        "class HookCheck:\n"
        "    id = 'hook-check'\n"
        "    def exemptions(self):\n"
        f"        {body}\n"
        "CHECKS = [HookCheck()]\n"
    )


def exemption_liveness_should_error_when_an_exemptions_hook_returns_none():
    ws = FakeWorkspace(files={
        "ratch_checks.py": _manifest_hook("return None"),
        "README.md": "x\n",
    })

    result = ExemptionLiveness().check(ws)

    assert result.state is State.ERROR
    assert "hook-check" in result.diagnostic
    assert "exemptions()" in result.diagnostic


def exemption_liveness_should_error_when_an_exemptions_hook_returns_a_string():
    ws = FakeWorkspace(files={
        "ratch_checks.py": _manifest_hook("return 'ab'"),
        "README.md": "x\n",
    })

    result = ExemptionLiveness().check(ws)

    assert result.state is State.ERROR
    assert "exemptions()" in result.diagnostic


def exemption_liveness_should_error_when_an_exemption_entry_is_malformed():
    ws = FakeWorkspace(files={
        "ratch_checks.py": _manifest_hook("return [('only-one',)]"),
        "README.md": "x\n",
    })

    result = ExemptionLiveness().check(ws)

    assert result.state is State.ERROR
    assert "malformed exemption entry" in result.diagnostic


def exemption_liveness_should_error_when_an_exemption_entry_has_non_string_items():
    ws = FakeWorkspace(files={
        "ratch_checks.py": _manifest_hook("return [('kind', 3)]"),
        "README.md": "x\n",
    })

    result = ExemptionLiveness().check(ws)

    assert result.state is State.ERROR
    assert "malformed exemption entry" in result.diagnostic


def exemption_liveness_should_accept_a_trailing_reserved_item_when_the_entry_is_live():
    manifest = (
        "class HookCheck:\n"
        "    id = 'hook-check'\n"
        "    def exemptions(self):\n"
        "        return [('exclude_paths', 'docs/**', '2099-01-01')]\n"
        "CHECKS = [HookCheck()]\n"
    )
    ws = FakeWorkspace(files={
        "ratch_checks.py": manifest,
        "docs/a.md": "x\n",
    })

    result = ExemptionLiveness().check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


def exemption_liveness_should_error_when_an_exemption_entry_is_a_string():
    ws = FakeWorkspace(files={
        "ratch_checks.py": _manifest_hook("return ['ab']"),
        "README.md": "x\n",
    })

    result = ExemptionLiveness().check(ws)

    assert result.state is State.ERROR
    assert "malformed exemption entry" in result.diagnostic


def exemption_liveness_should_be_not_applicable_when_only_non_path_entries_exist():
    manifest = (
        "class HookCheck:\n"
        "    id = 'hook-check'\n"
        "    def exemptions(self):\n"
        "        return [('allow_regex', 'x'), ('budget', 'app.py', 1200)]\n"
        "CHECKS = [HookCheck()]\n"
    )
    ws = FakeWorkspace(files={
        "ratch_checks.py": manifest,
        "app.py": "x = 1\n",
    })

    result = ExemptionLiveness().check(ws)

    assert result.state is State.NOT_APPLICABLE
    assert result.examined_n == 0


def exemption_liveness_should_still_check_path_kinds_when_regex_and_budget_entries_exist():
    manifest = (
        "class HookCheck:\n"
        "    id = 'hook-check'\n"
        "    def exemptions(self):\n"
        "        return [('allow_regex', 'x'), "
        "('exclude_paths', 'docs/**')]\n"
        "CHECKS = [HookCheck()]\n"
    )
    ws = FakeWorkspace(files={
        "ratch_checks.py": manifest,
        "README.md": "x\n",
    })

    result = ExemptionLiveness().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].identity == (
        "exemption-liveness", "hook-check", "exclude_paths:docs/**",
    )
    assert result.examined_n == 1


def _dated_manifest(kind, value_expr, extra=""):
    return (
        "from ratch.exemptions import until\n"
        "class HookCheck:\n"
        "    id = 'hook-check'\n"
        "    def exemptions(self):\n"
        f"        return [('{kind}', {value_expr})]\n"
        + extra +
        "CHECKS = [HookCheck()]\n"
    )


def exemption_liveness_should_fail_when_a_dated_exemption_is_expired():
    manifest = _dated_manifest(
        "exclude_paths", "until('docs/**', '2026-01-01')",
    )
    ws = FakeWorkspace(files={
        "ratch_checks.py": manifest,
        "docs/a.md": "x\n",
    }, today=datetime.date(2026, 6, 1))

    result = ExemptionLiveness().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].identity == (
        "exemption-liveness", "hook-check",
        "exclude_paths:docs/**:expired:2026-01-01",
    )
    assert result.measured is not None
    assert "nearest expiry 2026-01-01" in str(result.measured.value)


def exemption_liveness_should_pass_and_report_nearest_expiry_when_dates_are_today_and_future():
    manifest = (
        "from ratch.exemptions import until\n"
        "class HookCheck:\n"
        "    id = 'hook-check'\n"
        "    def exemptions(self):\n"
        "        return [('exclude_paths', until('docs/**', '2026-06-01')), "
        "('allow_regex', until('Bot', '2027-01-01'))]\n"
        "CHECKS = [HookCheck()]\n"
    )
    ws = FakeWorkspace(files={
        "ratch_checks.py": manifest,
        "docs/a.md": "x\n",
    }, today=datetime.date(2026, 6, 1))

    result = ExemptionLiveness().check(ws)

    assert result.state is State.PASS
    assert result.measured is not None
    assert "nearest expiry 2026-06-01" in str(result.measured.value)


def exemption_liveness_should_error_when_a_dated_exemption_has_a_malformed_date():
    manifest = (
        "class Bad(str):\n"
        "    expires = '2026-1-1'\n"
        "class HookCheck:\n"
        "    id = 'hook-check'\n"
        "    def exemptions(self):\n"
        "        return [('exclude_paths', Bad('docs/**'))]\n"
        "CHECKS = [HookCheck()]\n"
    )
    ws = FakeWorkspace(files={
        "ratch_checks.py": manifest,
        "docs/a.md": "x\n",
    })

    result = ExemptionLiveness().check(ws)

    assert result.state is State.ERROR
    assert "malformed expiry" in result.diagnostic


def exemption_liveness_should_fail_when_an_expired_skipped_kind_is_not_counted():
    manifest = _dated_manifest(
        "allow_regex", "until('Bot', '2000-01-01')",
    )
    ws = FakeWorkspace(files={
        "ratch_checks.py": manifest,
        "app.py": "x\n",
    }, today=datetime.date(2026, 6, 1))

    result = ExemptionLiveness().check(ws)

    assert result.state is State.FAIL
    assert result.examined_n == 0
    assert result.findings[0].anchor == "allow_regex:Bot:expired:2000-01-01"


def exemption_liveness_should_raise_when_until_receives_invalid_values_and_dates():
    from ratch.exemptions import until

    errors = []
    for value, expires in [("docs/**", "2026-1-1"), ("docs/**", "20260101"),
                           (True, "2026-01-01"), (1.5, "2026-01-01")]:
        try:
            until(value, expires)
        except ValueError as exc:
            errors.append(str(exc))

    assert len(errors) == 4


def exemption_liveness_should_raise_when_until_wraps_a_budget_path():
    from ratch.checks.injected_clock import InjectedClock
    from ratch.checks.loc_cap import LocCap
    from ratch.exemptions import until

    errors = []
    for factory in [
        lambda: LocCap(budgets={until("big.py", "2027-01-01"): 1200}),
        lambda: InjectedClock(budgets={until("big.py", "2027-01-01"): 2}),
    ]:
        try:
            factory()
        except ValueError as exc:
            errors.append(str(exc))

    assert len(errors) == 2


def exemption_liveness_should_pass_when_expiry_is_added_to_an_existing_exemption():
    from ratch.checks.exemption_growth import ExemptionGrowth
    old = _dated_manifest("exclude_paths", "'docs/**'")
    new = _dated_manifest(
        "exclude_paths", "until('docs/**', '2027-01-01')",
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
        today=datetime.date(2026, 6, 1),
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.PASS


def _scopes_manifest(body):
    return (
        "class HookCheck:\n"
        "    id = 'hook-check'\n"
        "    def scopes(self):\n"
        f"        {body}\n"
        "CHECKS = [HookCheck()]\n"
    )


def exemption_liveness_should_ignore_stale_scopes_when_check_scopes_is_off():
    ws = FakeWorkspace(files={
        "ratch_checks.py": _scopes_manifest("return [('paths', 'nope/**')]"),
        "README.md": "x\n",
    })

    default_result = ExemptionLiveness(check_scopes=False).check(ws)
    strict_result = ExemptionLiveness(check_scopes=True).check(ws)

    assert default_result.state is State.NOT_APPLICABLE
    assert strict_result.state is State.FAIL
    assert strict_result.findings[0].anchor == "scope:paths:nope/**"
    assert strict_result.examined_n == 1


def exemption_liveness_should_match_files_as_exact_paths_when_check_scopes_is_on():
    glob_ws = FakeWorkspace(files={
        "ratch_checks.py": _scopes_manifest("return [('files', '*.md')]"),
        "docs/a.md": "x\n",
    })
    exact_ws = FakeWorkspace(files={
        "ratch_checks.py": _scopes_manifest("return [('files', 'docs/a.md')]"),
        "docs/a.md": "x\n",
    })

    glob_result = ExemptionLiveness(check_scopes=True).check(glob_ws)
    exact_result = ExemptionLiveness(check_scopes=True).check(exact_ws)

    assert glob_result.state is State.FAIL
    assert glob_result.findings[0].anchor == "scope:files:*.md"
    assert exact_result.state is State.PASS
    assert exact_result.examined_n == 1


def exemption_liveness_should_pass_when_a_scope_path_glob_matches_tracked_files():
    ws = FakeWorkspace(files={
        "ratch_checks.py": _scopes_manifest("return [('paths', 'docs/**')]"),
        "docs/a.md": "x\n",
    })

    result = ExemptionLiveness(check_scopes=True).check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


def exemption_liveness_should_error_when_a_scopes_hook_is_malformed():
    cases = ["return None", "return 'docs/**'", "return [('paths',)]",
             "return [('bogus', 'docs/**')]"]

    errors = []
    for body in cases:
        ws = FakeWorkspace(files={
            "ratch_checks.py": _scopes_manifest(body),
            "README.md": "x\n",
        })
        result = ExemptionLiveness(check_scopes=True).check(ws)
        if result.state is State.ERROR:
            errors.append(result.diagnostic)

    assert len(errors) == len(cases)


def exemption_liveness_should_scope_only_explicit_paths_when_first_person_defaults_apply():
    from ratch.checks.first_person import NoFirstPerson

    default_scopes = NoFirstPerson().scopes()
    explicit_scopes = NoFirstPerson(paths=("docs/**",)).scopes()

    assert default_scopes == []
    assert explicit_scopes == [("paths", "docs/**")]
