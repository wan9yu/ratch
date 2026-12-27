"""loc-cap check."""
from ratch import rules
from ratch.check import Plant
from ratch.checks import (
    budget_missing_finding, budget_stale_finding, match_globs, path_scopes,
    sample_path,
)
from ratch.result import Finding, Result, State, verdict
from ratch.testing import FakeWorkspace


class LocCap:
    """Cap tracked Python modules at a line budget.

    Rule:
        No selected *.py file may exceed max_lines physical lines.
        paths=None scans every tracked Python file (this repo's default).
        budgets={path: cap} grandfathers a named file above max_lines;
        a file over max_lines without a budget fails, a budgeted file
        over its cap fails, and a budget that names an unexamined path
        or a file at or under max_lines is stale. The check never writes
        or lowers a budget.

    Why:
        A module that grows without bound hides complexity; a flat cap
        is a fact, not a smell score.

    Proven in:
        Line count of tracked Python files against a constructor
        ceiling (default 1000).

    Not this:
        Not cyclomatic complexity. Not a growth heatmap.
    """

    id = "loc-cap"
    kind = "gate"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, max_lines=1000, paths=None,
                 budgets=None):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self.max_lines = max_lines
        self.paths = None if paths is None else tuple(paths)
        self.budgets = {}
        for path, cap in (budgets or {}).items():
            if getattr(path, "expires", None) is not None:
                raise ValueError(
                    "until() is not supported on budget paths; "
                    "wrap the budget cap"
                )
            if (not isinstance(cap, int) or isinstance(cap, bool)
                    or cap < max_lines):
                raise ValueError("budgets must be ints >= max_lines")
            self.budgets[str(path)] = cap

    def config(self):
        return {
            "max_lines": rules.at_most(self.max_lines),
            "paths": None if self.paths is None else sorted(self.paths),
        }

    def check(self, ws):
        findings = []
        examined_n = 0
        counts = {}
        for path in ws.tracked_files():
            if self.paths is None and not path.endswith(".py"):
                continue
            if not match_globs(path, self.paths):
                continue
            examined_n += 1
            text = ws.read(path)
            n = text.count("\n")
            if text and not text.endswith("\n"):
                n += 1
            counts[path] = n
            cap = self.budgets.get(path, self.max_lines)
            if n > cap:
                findings.append(
                    Finding(self.id, path, "over-cap", count=n,
                            message=f"loc {n} > {cap}")
                )
        for path in self.budgets:
            if path not in counts:
                findings.append(budget_missing_finding(self.id, path))
            elif counts[path] <= self.max_lines:
                findings.append(
                    budget_stale_finding(
                        self.id, path, "stale budget: loc <= max_lines",
                    )
                )
        return Result(
            self.id, verdict(findings, examined_n, self.min_surface),
            examined_n=examined_n, skipped_n=ws.skipped_n, findings=findings,
        )

    def exemptions(self):
        return [
            ("budget", path, cap)
            for path, cap in sorted(self.budgets.items())
        ]

    def scopes(self):
        return path_scopes(self.paths)

    def plants(self, ws):
        excludes = tuple(self.budgets)
        path = sample_path(self.paths, excludes, suffix=".py")
        blob = "x = 1\n" * (self.max_lines + 1)
        yield Plant(
            label="over-cap",
            planted_ws=FakeWorkspace(files={path: blob}),
            expected=(self.id, path, "over-cap"),
        )

    def fixture(self, kit):
        files = {}
        for path, cap in self.budgets.items():
            if cap <= self.max_lines:
                raise ValueError(
                    "loc-cap budget at or below max_lines cannot be "
                    "self-tested"
                )
            files[path] = "x = 1\n" * (self.max_lines + 1)
        page = sample_path(self.paths, tuple(self.budgets), suffix=".py")
        files[page] = "x = 1\n"
        return FakeWorkspace(files=files)
