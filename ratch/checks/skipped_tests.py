"""no-skipped-tests check."""
import ast

from ratch.astscan import AstScan
from ratch.check import Plant
from ratch.checks import in_test_scope, sample_path
from ratch.result import Finding, Result, State
from ratch.testing import FakeWorkspace

_TARGETS = {
    "pytest": (
        "pytest.skip",
        "pytest.mark.skip",
        "pytest.mark.skipif",
        "pytest.importorskip",
    ),
    "unittest": (
        "unittest.skip",
        "unittest.skipIf",
        "unittest.skipUnless",
        "unittest.SkipTest",
        "unittest.case.SkipTest",
    ),
}
_ANCHORS = {
    "unittest.case.SkipTest": "unittest.SkipTest",
}


def _skip_hits(tree, frameworks):
    scan = AstScan(tree)
    targets = {}
    for framework in frameworks:
        for canonical in _TARGETS[framework]:
            targets[canonical] = _ANCHORS.get(canonical, canonical)
    hits = []
    for canonical, lineno in scan.load_targets():
        anchor = targets.get(canonical)
        if anchor is not None:
            hits.append((anchor, lineno))
    if "unittest" in frameworks:
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "skipTest"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "self"
            ):
                hits.append(("self.skipTest", node.lineno))
    return hits


class NoSkippedTests:
    """Forbid framework skip constructs in invariant tests.

    Rule:
        Selected tests must not contain configured framework skip
        constructs. paths=None uses tests/*.py (this repo's default); a
        given paths replaces that scope and exclude_paths always
        subtracts. frameworks= is a nonempty subset of ("pytest",
        "unittest"); both are on by default. pytest: pytest.skip,
        @pytest.mark.skip/skipif (including pytestmark/marks values),
        pytest.importorskip (any load of those canonical names, aliases
        resolved). unittest: @unittest.skip/skipIf/skipUnless
        (class/method/function), self.skipTest on literal self, raise
        unittest.SkipTest (any load). xfail and expectedFailure are not
        skip; strings, comments, dynamic getattr and other receivers are
        ignored. One finding per AST occurrence, with line numbers.

    Why:
        skip turns a gate into a silent pass; invariants must fail out
        loud with an assertion or pytest.fail instead.

    Proven in:
        Invariant tests must fail out loud, never skip into a silent
        green; pytest and unittest are both covered.

    Not this:
        Not a ban on pytest.fail. Not a ban on e2e environment skips;
        narrow with paths=. Not xfail/expectedFailure. Not dynamic
        getattr, reflection, star imports, or relative imports.
    """

    id = "no-skipped-tests"
    kind = "gate"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, paths=None, exclude_paths=(),
                 frameworks=("pytest", "unittest")):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        frameworks = tuple(frameworks)
        if not frameworks or any(
            framework not in _TARGETS for framework in frameworks
        ):
            raise ValueError(
                "frameworks must be a nonempty subset of pytest, unittest"
            )
        self.min_surface = min_surface
        self.paths = None if paths is None else tuple(paths)
        self.exclude_paths = tuple(exclude_paths)
        self.frameworks = frameworks

    def _state(self, findings, examined_n):
        if findings:
            return State.FAIL
        if examined_n < self.min_surface:
            return State.VACUOUS
        return State.PASS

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
            for anchor, lineno in _skip_hits(tree, self.frameworks):
                findings.append(
                    Finding(self.id, path, anchor, line=lineno,
                            message=f"skipped test: {anchor}")
                )
        return Result(
            self.id, self._state(findings, examined_n),
            examined_n=examined_n, skipped_n=ws.skipped_n,
            unparseable_n=ws.unparseable_n, findings=findings,
        )

    def exemptions(self):
        return [
            ("exclude_paths", glob) for glob in self.exclude_paths
        ]

    def plants(self, ws):
        path = sample_path(self.paths, self.exclude_paths, suffix=".py")
        if "pytest" in self.frameworks:
            yield Plant(
                label="pytest-skip",
                planted_ws=FakeWorkspace(files={
                    path: "import pytest\npytest.skip('x')\n",
                }),
                expected=(self.id, path, "pytest.skip"),
            )
        if "unittest" in self.frameworks:
            yield Plant(
                label="unittest-skip",
                planted_ws=FakeWorkspace(files={
                    path: (
                        "import unittest\n"
                        "@unittest.skip('why')\n"
                        "def test_x(self):\n"
                        "    pass\n"
                    ),
                }),
                expected=(self.id, path, "unittest.skip"),
            )
            yield Plant(
                label="unittest-skipTest",
                planted_ws=FakeWorkspace(files={
                    path: (
                        "import unittest\n"
                        "class T(unittest.TestCase):\n"
                        "    def test_x(self):\n"
                        "        self.skipTest('why')\n"
                    ),
                }),
                expected=(self.id, path, "self.skipTest"),
            )

    def fixture(self, kit):
        path = sample_path(self.paths, self.exclude_paths, suffix=".py")
        return FakeWorkspace(files={
            path: "def test_ok():\n    assert 1 == 1\n",
        })
