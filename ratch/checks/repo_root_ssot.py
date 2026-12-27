"""tests-repo-root-ssot check."""
from ratch import rules
import ast

from ratch.check import Plant
from ratch.checks import in_test_scope, sample_path, path_scopes
from ratch.result import Finding, Result, State, verdict
from ratch.testing import FakeWorkspace


def _chain(node):
    """Return (found, climbs) for an expression chain rooted at __file__.

    climbs is None when a .parents[...] index cannot be resolved.
    """
    if isinstance(node, ast.Name) and node.id == "__file__":
        return (True, 0)
    if isinstance(node, ast.Call):
        if node.args:
            chain = _chain(node.args[0])
            if chain is not None:
                return chain
        if isinstance(node.func, ast.Attribute):
            chain = _chain(node.func.value)
            if chain is not None:
                return chain
        return None
    if isinstance(node, ast.Attribute):
        base = _chain(node.value)
        if base is None:
            return None
        if node.attr == "parent":
            climbs = None if base[1] is None else base[1] + 1
            return (True, climbs)
        return None
    if isinstance(node, ast.Subscript):
        if (
            isinstance(node.value, ast.Attribute)
            and node.value.attr == "parents"
        ):
            base = _chain(node.value.value)
            if base is None:
                return None
            if base[1] is None:
                return (True, None)
            sl = node.slice
            if (
                isinstance(sl, ast.Constant)
                and isinstance(sl.value, int)
                and not isinstance(sl.value, bool)
                and sl.value >= 0
            ):
                return (True, base[1] + sl.value + 1)
            return (True, None)
        return None
    return None


def _walks_root(tree, depth):
    for node in ast.walk(tree):
        chain = _chain(node)
        if chain is None:
            continue
        _found, climbs = chain
        if climbs is None or climbs >= depth:
            lineno = getattr(node, "lineno", None)
            return lineno if isinstance(lineno, int) else 1
    return None


class RepoRootSSot:
    """Require tests to import one repository-root helper.

    Rule:
        Tracked tests/*.py other than the configured ssot module must
        not compute the repo root from __file__ via parent.parent or
        .parents[N]. paths=None uses tests/*.py; a given paths replaces
        that scope and exclude_paths always subtracts. Matching is AST
        based: __file__ chains count .parent steps and literal
        .parents[N] (N+1 steps), pass through .resolve()/.absolute()/
        .expanduser() and Call wrappers whose first argument wraps
        __file__; a chain is flagged when climbs >= the tracked path's
        component count (root or above). Dynamic or negative
        .parents[...] is unresolved and stays flagged; comments and
        strings no longer match.

    Why:
        Seven copies of Path(__file__).parent.parent drift independently;
        one helper is the SSOT.

    Proven in:
        An AST scan over test modules; the ssot file is the one allowed
        to walk parents. Unparseable test files fail via the runner.

    Not this:
        Not a full pathlib SSOT. Not a ban on Path(__file__) for a
        fixture next to the test. Importing the helper PASSes. ssot=
        may be an existing helpers module, not a new repo_root.py.
        Variable indirection such as HERE = Path(__file__).parent is not
        resolved; fixture-relative walks in nested dirs pass by depth,
        and exclude_paths= or ssot= remain the overrides.
    """

    id = "tests-repo-root-ssot"
    kind = "gate"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, ssot="tests/repo_root.py",
                 paths=None, exclude_paths=()):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self.ssot = ssot
        self.paths = None if paths is None else tuple(paths)
        self.exclude_paths = tuple(exclude_paths)

    def config(self):
        return {
            "ssot": self.ssot,
            "paths": None if self.paths is None else sorted(self.paths),
        }

    def check(self, ws):
        findings = []
        examined_n = 0
        for path in ws.tracked_files():
            if not in_test_scope(path, self.paths, self.exclude_paths):
                continue
            if path == self.ssot:
                continue
            examined_n += 1
            tree = ws.ast(path)
            if tree is None:
                continue
            depth = path.count("/") + 1
            line = _walks_root(tree, depth)
            if line is not None:
                findings.append(
                    Finding(self.id, path, "parent.parent", line=line,
                            message="repo root walked from __file__")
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
        src = "root = pathlib.Path(__file__).resolve().parent.parent\n"
        path = sample_path(self.paths, self.exclude_paths, suffix=".py")
        if path == self.ssot:
            raise ValueError("ssot path itself cannot be the plant target")
        yield Plant(
            label="walk",
            planted_ws=FakeWorkspace(files={path: src}),
            expected=(self.id, path, "parent.parent"),
        )

    def fixture(self, kit):
        path = sample_path(self.paths, self.exclude_paths, suffix=".py")
        if path == self.ssot:
            path = "tests/t.py" if self.ssot != "tests/t.py" else "tests/other.py"
        module = self.ssot[:-3].replace("/", ".") if self.ssot.endswith(".py") else self.ssot
        return FakeWorkspace(files={
            self.ssot: "ROOT = 1\n",
            path: f"from {module} import ROOT\n",
        })
