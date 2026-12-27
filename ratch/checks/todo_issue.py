"""todo-has-issue-ref check."""
from __future__ import annotations

from ratch import rules

import re

from ratch.check import Plant
from ratch.checks import in_scope, sample_path, path_scopes
from ratch.result import Finding, Result, State, verdict
from ratch.testing import FakeWorkspace

_MARKERS = ("TO" + "DO", "FIX" + "ME", "XX" + "X", "HA" + "CK")
_MARK = re.compile(
    r"\b(?:" + "|".join(
        m + ("(?!-X)" if m == "XX" + "X" else "") for m in _MARKERS
    ) + r")\b"
)
_REF = re.compile(r"\(#\d+\)")


class TodoHasIssueRef:
    """Require an issue citation on debt markers.

    Rule:
        A tracked line that contains a debt-marker word must also
        carry an issue ref of the form (#N). The masked-data marker
        does not match hyphenated masked numbers. paths= selects files;
        exclude_paths= subtracts (both match_globs).

    Why:
        An unmarked debt item has no owner and no ticket; a machine
        can prove each marker points at a numbered issue.

    Proven in:
        A debt-marker line must carry an issue citation of the form
        (#N).

    Not this:
        Not a requirement to file the issue. Not a style rule on
        comment wording beyond the marker and the (#N) shape. Not
        comments-only scanning (no per-language parser); use exclude_paths
        for docs/fixtures prose.
    """

    id = "todo-has-issue-ref"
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
            if not in_scope(path, self.paths, self.exclude_paths):
                continue
            examined_n += 1
            for lineno, line in enumerate(
                ws.read(path).splitlines(), start=1,
            ):
                if _MARK.search(line) and not _REF.search(line):
                    anchor = " ".join(line.split())
                    findings.append(
                        Finding(self.id, path, anchor, line=lineno,
                                message=f"debt marker: {anchor}")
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
        line = _MARKERS[0] + " fix this"
        yield Plant(
            label="debt-unreferenced",
            planted_ws=FakeWorkspace(files={path: line + "\n"}),
            expected=(self.id, path, line),
        )

    def fixture(self, kit):
        path = sample_path(self.paths, self.exclude_paths, suffix=".py")
        return FakeWorkspace(files={
            path: _MARKERS[0] + " fix this (#12)\n",
        })
