"""no-skipped-tests check."""
from ratch import rules
import ast
import re
from collections import Counter

from ratch.astscan import AstScan
from ratch.check import Plant
from ratch.checks import in_test_scope, sample_path, path_scopes
from ratch.result import Finding, Result, State, verdict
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


def _literal_str(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _keyword_literal(call, name):
    for keyword in call.keywords:
        if keyword.arg == name:
            return _literal_str(keyword.value)
    return None


def _skip_hits(tree, frameworks, allow_rules=()):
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
    used = set()
    if "pytest" in frameworks and allow_rules:
        suppressed = Counter()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            canonical = scan.canonical(node.func)
            if "pytest.importorskip" in canonical:
                if node.args:
                    module = _literal_str(node.args[0])
                else:
                    module = _keyword_literal(node, "modname")
                if module is not None:
                    for index, (kind, value, _rx) in enumerate(allow_rules):
                        if kind == "importorskip" and value == module:
                            used.add(index)
                            suppressed[("pytest.importorskip", node.lineno)] += 1
            if "pytest.mark.skipif" in canonical:
                reason = _keyword_literal(node, "reason")
                if reason is not None:
                    for index, (kind, _value, rx) in enumerate(allow_rules):
                        if kind == "skipif_reason" and rx.search(reason):
                            used.add(index)
                            suppressed[("pytest.mark.skipif", node.lineno)] += 1
        if suppressed:
            filtered = []
            for anchor, lineno in hits:
                key = (anchor, lineno)
                if suppressed.get(key, 0) > 0:
                    suppressed[key] -= 1
                    continue
                filtered.append((anchor, lineno))
            hits = filtered
    return hits, used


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
        unittest.SkipTest (any load). allow=() accepts structured
        (kind, value) rules: ("importorskip", module) for a literal
        pytest.importorskip positional/modname argument, and
        ("skipif_reason", regex) for a literal skipif reason keyword;
        dynamic/non-literal constructs stay findings, stale allow FAIL,
        and allow entries surface as skip_allow_importorskip /
        skip_allow_skipif_reason exemptions for growth ratcheting.
        xfail and expectedFailure are not skip; strings, comments,
        dynamic getattr and other receivers are ignored. One finding per
        AST occurrence, with line numbers.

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
                 frameworks=("pytest", "unittest"), allow=()):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        frameworks = tuple(frameworks)
        if not frameworks or any(
            framework not in _TARGETS for framework in frameworks
        ):
            raise ValueError(
                "frameworks must be a nonempty subset of pytest, unittest"
            )
        rules = []
        for entry in allow:
            try:
                kind, value = entry
            except (TypeError, ValueError):
                raise ValueError(
                    "allow entries must be (kind, value) pairs"
                ) from None
            if kind not in ("importorskip", "skipif_reason"):
                raise ValueError(
                    "allow kind must be importorskip or skipif_reason"
                )
            if not isinstance(value, str) or not value:
                raise ValueError("allow value must be a nonempty string")
            rx = None
            if kind == "skipif_reason":
                try:
                    rx = re.compile(value)
                except re.error as exc:
                    raise ValueError(
                        f"invalid skipif_reason regex: {exc}"
                    ) from exc
            rules.append((kind, value, rx))
        if rules and "pytest" not in frameworks:
            raise ValueError("allow requires the pytest framework")
        self.min_surface = min_surface
        self.paths = None if paths is None else tuple(paths)
        self.exclude_paths = tuple(exclude_paths)
        self.frameworks = frameworks
        self.allow = tuple(allow)
        self._allow_rules = tuple(rules)

    def config(self):
        return {
            "paths": None if self.paths is None else sorted(self.paths),
            "frameworks": rules.superset(self.frameworks),
        }

    def check(self, ws):
        findings = []
        examined_n = 0
        used = set()
        for path in ws.tracked_files():
            if not in_test_scope(path, self.paths, self.exclude_paths):
                continue
            examined_n += 1
            tree = ws.ast(path)
            if tree is None:
                continue
            hits, local_used = _skip_hits(
                tree, self.frameworks, self._allow_rules,
            )
            used.update(local_used)
            for anchor, lineno in hits:
                findings.append(
                    Finding(self.id, path, anchor, line=lineno,
                            message=f"skipped test: {anchor}")
                )
        for index, (kind, value, _rx) in enumerate(self._allow_rules):
            if index in used:
                continue
            findings.append(
                Finding(
                    self.id, "<allow>", f"allow:{kind}:{value}",
                    message=f"stale skip allow: {kind}={value}",
                )
            )
        return Result(
            self.id, verdict(findings, examined_n, self.min_surface),
            examined_n=examined_n, skipped_n=ws.skipped_n,
            unparseable_n=ws.unparseable_n, findings=findings,
        )

    def exemptions(self):
        entries = [
            ("exclude_paths", glob) for glob in self.exclude_paths
        ]
        for kind, value, _rx in self._allow_rules:
            entries.append((f"skip_allow_{kind}", value))
        return entries

    def scopes(self):
        return path_scopes(self.paths)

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
        lines = []
        for kind, value, rx in self._allow_rules:
            if kind == "importorskip":
                lines.append("import pytest\n"
                             f"pytest.importorskip({value!r})")
            else:
                reason = value
                if rx is not None and rx.search(reason) is None:
                    reason = value.lstrip("^").rstrip("$")
                if rx is not None and rx.search(reason) is None:
                    raise ValueError(
                        "cannot synthesize skipif reason matching "
                        f"{value!r}; use sample_limited(instance, reason)"
                    )
                lines.append(
                    "import pytest\n"
                    f"@pytest.mark.skipif(True, reason={reason!r})\n"
                    "def test_ok():\n"
                    "    pass"
                )
        if not lines:
            lines.append("def test_ok():\n    assert 1 == 1")
        return FakeWorkspace(files={
            path: "\n".join(lines) + "\n",
        })
