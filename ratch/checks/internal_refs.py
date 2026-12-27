"""no-internal-refs check."""
from ratch import rules
from ratch.check import Plant
from ratch.checks import in_scope, sample_path, path_scopes
from ratch.result import Finding, Result, State, verdict
from ratch.testing import FakeWorkspace

# Assembled so this module does not contain the forbidden path prefix.
_NEEDLE = "inter" + "nal/"
_SKIP = {".gitignore"}


class NoInternalRefs:
    """Forbid pointers into the gitignored working-notes tree.

    Rule:
        Tracked files other than .gitignore must not contain any
        configured needle, in content or in the path. needles=() is
        idle: VACUOUS, no scan. paths= selects files; exclude_paths=
        subtracts (both match_globs).

    Why:
        That tree is never shipped. A proven_in or comment that names
        it is a map to files GitHub does not have, and a leak of
        process notes that were meant to stay local.

    Proven in:
        This repository, after a shipped proven_in tuple named a
        gitignored working-notes tree that GitHub does not carry.

    Not this:
        Not a ban on the word in identifiers without the trailing
        slash. Not a scan of .gitignore, which must name the skip.
        Not a ban on product codenames; pass those as needles= or
        keep a consumer twin. Not boundary regexes: matching is a plain
        substring; use paths/exclude_paths or a narrower needle.
    """

    id = "no-internal-refs"
    kind = "gate"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, needles=(), paths=None, exclude_paths=()):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self.needles = tuple(needles)
        self.paths = None if paths is None else tuple(paths)
        self.exclude_paths = tuple(exclude_paths)

    def config(self):
        return {
            "needles": rules.superset(self.needles),
            "paths": None if self.paths is None else sorted(self.paths),
        }

    def check(self, ws):
        if not self.needles:
            return Result(
                self.id, State.VACUOUS, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
            )
        findings = []
        examined_n = 0
        for path in ws.tracked_files():
            if not in_scope(path, self.paths, self.exclude_paths):
                continue
            if path in _SKIP:
                continue
            examined_n += 1
            text = ws.read(path)
            for needle in self.needles:
                if needle in path:
                    findings.append(
                        Finding(self.id, path, path,
                                message="needle in path")
                    )
                    break
                if needle in text:
                    lineno = next(
                        (i for i, line in enumerate(
                            text.splitlines(), start=1)
                         if needle in line),
                        None,
                    )
                    findings.append(
                        Finding(self.id, path, needle, line=lineno,
                                message="needle in content")
                    )
                    break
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
        for needle in self.needles:
            path = sample_path(
                self.paths, self.exclude_paths, suffix=".py",
            )
            leak = needle + "notes.md"
            yield Plant(
                label=f"notes-prefix:{needle}",
                planted_ws=FakeWorkspace(files={path: leak + "\n"}),
                expected=(self.id, path, needle),
            )

    def fixture(self, kit):
        path = sample_path(
            self.paths, self.exclude_paths, suffix=".py",
        )
        return FakeWorkspace(files={path: "x = 1\n"})
