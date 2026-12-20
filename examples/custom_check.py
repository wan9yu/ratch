"""A manifest-local check example: forbid a token in tracked markdown.

Copy the class into a local module imported by ratch_checks.py. The runner
reads kind and min_surface via getattr; the optional exemptions() hook is
experimental until 0.2.0 and is consumed by exemption-liveness.
"""
from ratch.check import Plant
from ratch.checks import match_globs
from ratch.result import Finding, Result, State
from ratch.testing import FakeWorkspace

_TOKEN = "SECRET-EXAMPLE"


class NoExampleToken:
    """Forbid the SECRET-EXAMPLE token in tracked markdown.

    Rule:
        Tracked *.md files outside exclude_paths must not contain the
        SECRET-EXAMPLE token.

    Why:
        A copy-pasted example token leaks into docs; a machine can prove
        its absence in every tracked markdown file.

    Proven in:
        A line scan over tracked markdown with a plant and clean fixture.

    Not this:
        Not a general secret scanner; a local example check.
    """

    id = "no-example-token"
    tier = "A"
    kind = "gate"
    scope = "global"
    proven_in = ()
    confidence = "inferred"
    tolerates_unparseable = False
    min_surface = 1

    def __init__(self, min_surface=1, exclude_paths=()):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self.exclude_paths = tuple(exclude_paths)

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
            if not path.endswith(".md"):
                continue
            if self.exclude_paths and match_globs(path, self.exclude_paths):
                continue
            examined_n += 1
            for lineno, line in enumerate(
                ws.read(path).splitlines(), start=1,
            ):
                if _TOKEN in line:
                    anchor = " ".join(line.split())
                    findings.append(
                        Finding(self.id, path, anchor, line=lineno,
                                message=f"example token: {anchor}")
                    )
        return Result(
            self.id, self._state(findings, examined_n),
            examined_n=examined_n, skipped_n=ws.skipped_n, findings=findings,
        )

    def exemptions(self):
        return [
            ("exclude_paths", glob) for glob in self.exclude_paths
        ]

    def plants(self, ws):
        yield Plant(
            label="token",
            planted_ws=FakeWorkspace(files={
                "docs/leak.md": f"token: {_TOKEN}\n",
            }),
            expected=(self.id, "docs/leak.md", f"token: {_TOKEN}"),
        )

    def fixture(self, kit):
        return FakeWorkspace(files={
            "README.md": "The ratchet turns one way.\n",
        })
