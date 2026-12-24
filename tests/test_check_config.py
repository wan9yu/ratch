import pytest

from ratch.checks import sample_path
from ratch.checks.doc_cli import DocCliExamplesValid
from ratch.checks.exemption_growth import ExemptionGrowth
from ratch.checks.first_person import NoFirstPerson
from ratch.checks.forbidden_literal import NoForbiddenLiteral
from ratch.checks.hash_named_test import NoHashNamedTest
from ratch.checks.injected_clock import InjectedClock
from ratch.checks.internal_refs import NoInternalRefs
from ratch.checks.loc_cap import LocCap
from ratch.checks.repo_root_ssot import RepoRootSSot
from ratch.checks.todo_issue import TodoHasIssueRef
from ratch.checks.vacuous_assert import NoVacuousAssert
from ratch.testing import assert_bites


def sample_path_should_raise_when_paths_is_empty():
    paths = ()

    with pytest.raises(ValueError) as raised:
        sample_path(paths)

    assert "paths is empty" in str(raised.value)


def sample_path_should_raise_when_every_candidate_is_excluded():
    paths = ("docs/**",)

    with pytest.raises(ValueError) as raised:
        sample_path(paths, excludes=paths)

    assert "no in-scope sample" in str(raised.value)


def config_aware_path_checks_should_bite_when_scope_is_non_default(tmp_path):
    checks = [
        NoVacuousAssert(paths=("pkg/**",), exclude_paths=("pkg/skip/**",)),
        TodoHasIssueRef(paths=("pkg/**",), exclude_paths=("pkg/skip/**",)),
        NoHashNamedTest(paths=("pkg/**",), exclude_paths=("pkg/skip/**",)),
        NoInternalRefs(
            needles=("ZZ-needle",), paths=("pkg/**",),
            exclude_paths=("pkg/skip/**",),
        ),
        RepoRootSSot(
            ssot="pkg/root.py", paths=("pkg/**",),
            exclude_paths=("pkg/skip/**",),
        ),
        DocCliExamplesValid(paths=("docs/**",)),
    ]

    results = []
    for check in checks:
        try:
            assert_bites(check, tmp_path)
            results.append("ok")
        except Exception as exc:
            results.append(f"{check.id}: {exc}")

    assert results == ["ok"] * len(checks)


def config_aware_loc_cap_should_bite_when_budgets_are_configured(tmp_path):
    check = LocCap(max_lines=10, budgets={"src/big.py": 12})

    assert_bites(check, tmp_path)

    assert check.id


def config_aware_injected_clock_should_bite_when_paths_and_budgets_are_configured(tmp_path):
    check = InjectedClock(
        clock_paths=("seam/clock.py",),
        paths=("src/**",),
        budgets={"src/app.py": 2},
    )

    assert_bites(check, tmp_path)

    assert check.id


def config_aware_exemption_growth_should_bite_when_anchor_is_configured(tmp_path):
    check = ExemptionGrowth(anchor="v-test")

    assert_bites(check, tmp_path)

    assert check.id


def config_aware_no_forbidden_literal_should_bite_when_excludes_are_configured(tmp_path):
    check = NoForbiddenLiteral(
        patterns=("ban[n]ed",), exclude_paths=("planted/**",),
    )

    assert_bites(check, tmp_path)

    assert check.id


def config_aware_no_first_person_should_bite_when_docstrings_and_excludes_are_configured(tmp_path):
    check = NoFirstPerson(
        docstrings=True, exclude_paths=("docs/skip/**",),
    )

    assert_bites(check, tmp_path)

    assert check.id


def config_aware_no_first_person_should_bite_when_first_glob_is_excluded(tmp_path):
    check = NoFirstPerson(
        docstrings=True, exclude_paths=("*.md",),
    )

    assert_bites(check, tmp_path)

    assert check.id
