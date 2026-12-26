"""No-pytest-skip check (deprecated; use NoSkippedTests; removal in 0.3.0)."""
from __future__ import annotations

import ast
import warnings

from ratch.check import Plant
from ratch.checks import in_test_scope, path_scopes
from ratch.result import Finding, Result, State, verdict
from ratch.testing import FakeWorkspace


def _is_pytest_skip(node):
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    return (
        isinstance(func, ast.Attribute)
        and func.attr == "skip"
        and isinstance(func.value, ast.Name)
        and func.value.id == "pytest"
    )


class NoPytestSkip:
    """Forbid pytest.skip in invariant tests.

    Rule:
        Selected tests must not call pytest.skip. paths=None uses
        tests/*.py (this repo's default); a given paths replaces that
        scope and exclude_paths always subtracts. Consumers with e2e
        hardware skips should pass paths= for the invariant glob.

    Deprecated:
        Use NoSkippedTests; NoPytestSkip is kept for old anchor manifests
        and emits DeprecationWarning. Removal target: 0.3.0.

    Why:
        skip turns a gate into a silent pass; invariants must fail
        out loud with pytest.fail instead.

    Proven in:
        Invariant tests must fail out loud, never pytest.skip into a
        silent green.

    Not this:
        Not a ban on pytest.fail. Not a ban on e2e environment skips;
        narrow with paths=. Not a report of an aliased import such as
        from pytest import skip then skip(), nor of
        @pytest.mark.skip or @pytest.mark.skipif.
    """

    id = "no-pytest-skip"
    kind = "gate"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, paths=None, exclude_paths=()):
        warnings.warn(
            "NoPytestSkip is deprecated; use NoSkippedTests; "
            "removal in 0.3.0",
            DeprecationWarning, stacklevel=2,
        )
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self.paths = None if paths is None else tuple(paths)
        self.exclude_paths = tuple(exclude_paths)

    def check(self, ws):
        findings = []
        examined_n = 0
        for path in ws.tracked_files():
            if not in_test_scope(path, self.paths, self.exclude_paths):
                continue
            examined_n += 1
            tree = ws.ast(path)
            if tree is None:
                continue
            for node in ast.walk(tree):
                if _is_pytest_skip(node):
                    findings.append(
                        Finding(self.id, path, "pytest.skip",
                                message="pytest.skip in tests")
                    )
        return Result(
            self.id, verdict(findings, examined_n, self.min_surface),
            examined_n=examined_n, skipped_n=ws.skipped_n,
            unparseable_n=ws.unparseable_n, findings=findings,
        )

    def exemptions(self):
        return [
            ("exclude_paths", glob) for glob in self.exclude_paths
        ]


    def scopes(self):
        return path_scopes(self.paths)

    def plants(self, ws):
        src = "import pytest\npytest.skip('x')\n"
        yield Plant(
            label="pytest-skip",
            planted_ws=FakeWorkspace(files={"tests/t.py": src}),
            expected=(self.id, "tests/t.py", "pytest.skip"),
        )

    def fixture(self, kit):
        return FakeWorkspace(files={"tests/t.py": "assert True is False, 'x'\n"})
