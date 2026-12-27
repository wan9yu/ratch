"""No-hash-named-test check."""
from __future__ import annotations

from ratch import rules

import re

from ratch.check import Plant
from ratch.checks import in_test_scope, sample_path, path_scopes
from ratch.result import Finding, Result, State, verdict
from ratch.testing import FakeWorkspace

_HEX_STEM = re.compile(r"_[a-f0-9]{6,8}$")


def _stem(path):
    return path.rsplit("/", 1)[-1].removesuffix(".py")


class NoHashNamedTest:
    """Forbid opaque hex suffixes on test filenames.

    Rule:
        No tracked tests/*.py stem may end in underscore plus 6 to 8
        hex digits. paths=None uses tests/*.py; a given paths replaces
        that scope and exclude_paths always subtracts.

    Why:
        A truncated hash in a filename is opaque once the commit is
        forgotten; a readable stem stays reviewable.

    Proven in:
        A test filename must not end in underscore plus six to eight
        hex digits once the SHA is forgotten.

    Not this:
        Not a ban on hex elsewhere in the path. Not a check on non-test
        modules.
    """

    id = "no-hash-named-test"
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
            if _HEX_STEM.search(_stem(path)):
                findings.append(
                    Finding(self.id, path, path,
                            message=f"hash-named test: {path}")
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
        path = sample_path(
            self.paths, self.exclude_paths, suffix="_a1b2c3d4.py",
        )
        yield Plant(
            label="hex-stem",
            planted_ws=FakeWorkspace(files={path: "x = 1\n"}),
            expected=(self.id, path, path),
        )

    def fixture(self, kit):
        path = sample_path(
            self.paths, self.exclude_paths, suffix="_foo.py",
        )
        return FakeWorkspace(files={path: "x = 1\n"})
