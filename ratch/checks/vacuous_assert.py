"""No-vacuous-assert check."""
from __future__ import annotations

from ratch import rules

import re

from ratch.check import Plant
from ratch.checks import in_test_scope, sample_path, path_scopes
from ratch.result import Finding, Result, State, verdict
from ratch.testing import FakeWorkspace

_RX = re.compile(r"^\s*assert (?:True|False)\s*(?:#.*)?$")


class NoVacuousAssert:
    """Forbid placeholder assert True/False in tests.

    Rule:
        No tracked tests/*.py line may be a message-less assert True or
        assert False. paths=None uses tests/*.py; a given paths replaces
        that scope and exclude_paths always subtracts.

    Why:
        A placeholder assert proves nothing and can hide a missing
        check; the fail-path form with a message and assert x is True
        remain allowed.

    Proven in:
        Message-less assert True/False placeholders in tests, leaving
        assert False, "reason" and assert x is True.

    Not this:
        Not a ban on assert False with a reason, nor on assert x is True.
    """

    id = "no-vacuous-assert"
    kind = "gate"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, paths=None, exclude_paths=()):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self.paths = None if paths is None else tuple(paths)
        self.exclude_paths = tuple(exclude_paths)

    def config(self):
        return {
            "paths": None if self.paths is None else sorted(self.paths),
        }

    def check(self, ws):
        findings = []
        examined_n = 0
        for path in ws.tracked_files():
            if not in_test_scope(path, self.paths, self.exclude_paths):
                continue
            examined_n += 1
            for lineno, line in enumerate(
                ws.read(path).splitlines(), start=1,
            ):
                if _RX.search(line):
                    anchor = " ".join(line.split())
                    findings.append(
                        Finding(self.id, path, anchor, line=lineno,
                                message=f"vacuous assert: {anchor}")
                    )
        return Result(
            self.id, verdict(findings, examined_n, self.min_surface),
            examined_n=examined_n, skipped_n=ws.skipped_n, findings=findings,
        )

    def exemptions(self):
        return [
            ("exclude_paths", glob) for glob in self.exclude_paths
        ]


    def scopes(self):
        return path_scopes(self.paths)

    def plants(self, ws):
        path = sample_path(self.paths, self.exclude_paths, suffix=".py")
        line = "assert True"
        yield Plant(
            label="assert-true",
            planted_ws=FakeWorkspace(files={path: line + "\n"}),
            expected=(self.id, path, line),
        )

    def fixture(self, kit):
        path = sample_path(self.paths, self.exclude_paths, suffix=".py")
        return FakeWorkspace(files={path: "assert value is True\n"})
