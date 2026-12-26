import importlib

import pytest

from ratch.registry import discover
from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites

ValueParity = importlib.import_module(
    "ratch.checks.value_parity"
).ValueParity

_SOURCE = ("pyproject.toml", r'^version = "([^"]+)"')
_TARGET = ("pkg/__init__.py", r'^__version__ = "([^"]+)"')


def value_parity_should_fail_when_a_target_value_differs():
    ws = FakeWorkspace(files={
        "pyproject.toml": 'version = "1.2.3"\n',
        "pkg/__init__.py": '__version__ = "1.2.4"\n',
    })

    result = ValueParity(source=_SOURCE, targets=(_TARGET,)).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].identity == (
        "value-parity", "pkg/__init__.py", "mismatch",
    )


def value_parity_should_pass_when_every_target_matches_the_source():
    ws = FakeWorkspace(files={
        "pyproject.toml": 'version = "1.2.3"\n',
        "pkg/__init__.py": '__version__ = "1.2.3"\n',
    })

    result = ValueParity(source=_SOURCE, targets=(_TARGET,)).check(ws)

    assert result.state is State.PASS


def value_parity_should_pass_when_all_target_matches_equal_the_source():
    ws = FakeWorkspace(files={
        "pyproject.toml": 'version = "1.2.3"\n',
        "pkg/__init__.py": '__version__ = "1.2.3"\n__version__ = "1.2.3"\n',
    })

    result = ValueParity(source=_SOURCE, targets=(_TARGET,)).check(ws)

    assert result.state is State.PASS


def value_parity_should_fail_when_one_target_match_differs():
    ws = FakeWorkspace(files={
        "pyproject.toml": 'version = "1.2.3"\n',
        "pkg/__init__.py": '__version__ = "1.2.3"\n__version__ = "9.9.9"\n',
    })

    result = ValueParity(source=_SOURCE, targets=(_TARGET,)).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "mismatch"


def value_parity_should_fail_when_the_target_file_is_missing():
    ws = FakeWorkspace(files={"pyproject.toml": 'version = "1.2.3"\n'})

    result = ValueParity(source=_SOURCE, targets=(_TARGET,)).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].identity == (
        "value-parity", "pkg/__init__.py", "missing",
    )


def value_parity_should_fail_when_the_target_pattern_does_not_match():
    ws = FakeWorkspace(files={
        "pyproject.toml": 'version = "1.2.3"\n',
        "pkg/__init__.py": "x = 1\n",
    })

    result = ValueParity(source=_SOURCE, targets=(_TARGET,)).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "missing"


def value_parity_should_fail_when_the_target_capture_is_empty():
    target = ("pkg/__init__.py", r'^__version__(?: = "([^"]*)")?$')
    ws = FakeWorkspace(files={
        "pyproject.toml": 'version = "1.2.3"\n',
        "pkg/__init__.py": "__version__\n",
    })

    result = ValueParity(source=_SOURCE, targets=(target,)).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "missing"


def value_parity_should_error_when_the_source_file_is_missing():
    ws = FakeWorkspace(files={"pkg/__init__.py": '__version__ = "1.2.3"\n'})

    result = ValueParity(source=_SOURCE, targets=(_TARGET,)).check(ws)

    assert result.state is State.ERROR
    assert "source missing" in result.diagnostic


def value_parity_should_error_when_the_source_pattern_matches_zero_times():
    ws = FakeWorkspace(files={
        "pyproject.toml": "x = 1\n",
        "pkg/__init__.py": '__version__ = "1.2.3"\n',
    })

    result = ValueParity(source=_SOURCE, targets=(_TARGET,)).check(ws)

    assert result.state is State.ERROR
    assert "matched 0 times" in result.diagnostic


def value_parity_should_error_when_the_source_pattern_matches_multiple_times():
    ws = FakeWorkspace(files={
        "pyproject.toml": 'version = "1.2.3"\nversion = "1.2.4"\n',
        "pkg/__init__.py": '__version__ = "1.2.3"\n',
    })

    result = ValueParity(source=_SOURCE, targets=(_TARGET,)).check(ws)

    assert result.state is State.ERROR
    assert "matched 2 times" in result.diagnostic


def value_parity_should_error_when_the_source_capture_is_empty():
    source = ("pyproject.toml", r'^version(?: = "([^"]*)")?$')
    ws = FakeWorkspace(files={
        "pyproject.toml": "version\n",
        "pkg/__init__.py": '__version__ = "1.2.3"\n',
    })

    result = ValueParity(source=source, targets=(_TARGET,)).check(ws)

    assert result.state is State.ERROR
    assert "capture missing" in result.diagnostic


def value_parity_should_be_vacuous_when_targets_are_empty():
    ws = FakeWorkspace(files={"pyproject.toml": 'version = "1.2.3"\n'})

    result = ValueParity(source=_SOURCE, targets=()).check(ws)

    assert result.state is State.VACUOUS
    assert result.examined_n == 0


def value_parity_should_be_vacuous_when_default_constructed():
    ws = FakeWorkspace(files={"a.py": "x = 1\n"})

    result = ValueParity().check(ws)

    assert result.state is State.VACUOUS


def value_parity_should_raise_when_a_pattern_has_no_capture_group():
    invalid = [
        {"source": ("a.txt", "no-group")},
        {"source": _SOURCE, "targets": (("b.txt", "(x)(y)"),)},
    ]

    errors = []
    for kwargs in invalid:
        try:
            ValueParity(**kwargs)
        except ValueError as exc:
            errors.append(str(exc))

    assert len(errors) == len(invalid)


def value_parity_should_raise_when_min_surface_is_below_one():
    floor = 0

    with pytest.raises(ValueError) as raised:
        ValueParity(min_surface=floor)

    assert "min_surface" in str(raised.value)


def value_parity_should_bite_its_plants_when_checked_against_its_own_fixture(tmp_path):
    check = ValueParity(source=_SOURCE, targets=(_TARGET,))

    assert_bites(check, tmp_path)

    assert check.id


def value_parity_should_be_discoverable_when_registered_as_an_entry_point():
    catalog = discover()

    loaded = catalog.get("value-parity")

    assert loaded is ValueParity


def value_parity_should_aggregate_findings_when_one_of_two_targets_differs():
    second = ("README.md", r"^Current \(v([^)]+)\)$")
    ws = FakeWorkspace(files={
        "pyproject.toml": 'version = "1.2.3"\n',
        "pkg/__init__.py": '__version__ = "1.2.3"\n',
        "README.md": "Current (v9.9.9)\n",
    })

    result = ValueParity(source=_SOURCE, targets=(_TARGET, second)).check(ws)

    assert result.examined_n == 2
    assert [f.path for f in result.findings] == ["README.md"]


_CARGO_SOURCE = ("Cargo.toml", r'^version = "([^"]+)"')
_CARGO_TARGET = (
    "Cargo.lock", r'^name = "argus-redact"\r?\nversion = "([^"]+)"',
)
_CARGO_PY_TARGET = (
    "Cargo.lock",
    r'^name = "argus-redact-py"\r?\nversion = "([^"]+)"',
)


def value_parity_should_pass_when_a_multiline_target_ignores_unrelated_dependency_versions():
    ws = FakeWorkspace(files={
        "Cargo.toml": 'name = "argus-redact"\nversion = "0.8.24"\n',
        "Cargo.lock": (
            'name = "argus-redact"\nversion = "0.8.24"\n'
            'name = "dep"\nversion = "1.0.0"\n'
        ),
    })

    result = ValueParity(
        source=_CARGO_SOURCE, targets=(_CARGO_TARGET,), multiline=True,
    ).check(ws)

    assert result.state is State.PASS


def value_parity_should_fail_when_a_multiline_target_differs():
    ws = FakeWorkspace(files={
        "Cargo.toml": 'name = "argus-redact"\nversion = "0.8.24"\n',
        "Cargo.lock": 'name = "argus-redact"\nversion = "0.8.25"\n',
    })

    result = ValueParity(
        source=_CARGO_SOURCE, targets=(_CARGO_TARGET,), multiline=True,
    ).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == (
        f"mismatch:{_CARGO_TARGET[1]}"
    )
    assert result.findings[0].line == 2


def value_parity_should_report_distinct_anchors_when_two_multiline_targets_share_a_file():
    ws = FakeWorkspace(files={
        "Cargo.toml": 'name = "argus-redact"\nversion = "0.8.24"\n',
        "Cargo.lock": (
            'name = "argus-redact"\nversion = "0.8.25"\n'
            'name = "argus-redact-py"\nversion = "0.8.26"\n'
        ),
    })

    result = ValueParity(
        source=_CARGO_SOURCE,
        targets=(_CARGO_TARGET, _CARGO_PY_TARGET),
        multiline=True,
    ).check(ws)

    assert result.state is State.FAIL
    assert [f.anchor for f in result.findings] == [
        f"mismatch:{_CARGO_TARGET[1]}",
        f"mismatch:{_CARGO_PY_TARGET[1]}",
    ]


def value_parity_should_fail_when_a_multiline_target_package_is_missing():
    ws = FakeWorkspace(files={
        "Cargo.toml": 'name = "argus-redact"\nversion = "0.8.24"\n',
        "Cargo.lock": 'name = "dep"\nversion = "0.8.24"\n',
    })

    result = ValueParity(
        source=_CARGO_SOURCE, targets=(_CARGO_TARGET,), multiline=True,
    ).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == (
        f"missing:{_CARGO_TARGET[1]}"
    )


def value_parity_should_bite_multiline_plants_when_configured_with_the_sample_shape(tmp_path):
    target = ("Cargo.lock", r'^name = "pkg"\nversion = "([^"]+)"')
    check = ValueParity(
        source=_SOURCE, targets=(target,), multiline=True,
    )

    assert_bites(check, tmp_path)

    assert check.id


def value_parity_should_reject_selector_on_source_when_given():
    import pytest
    with pytest.raises(ValueError) as raised:
        ValueParity(
            source=("pyproject.toml", r'^version = "([^"]+)"', {"first": True}),
            targets=(("pkg.py", r'^__version__ = "([^"]+)"'),),
        )

    message = str(raised.value)

    assert "source does not accept a selector" in message
