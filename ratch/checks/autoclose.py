"""no-autoclose-keywords-in-commits check."""
import re

from ratch.check import Plant
from ratch.checks import anchor_error, anchor_measure
from ratch.result import Finding, Result, State
from ratch.testing import FakeWorkspace

_RX = re.compile(
    r"\b(?:fix(?:es|ed)?|close(?:s|d)?|resolve(?:s|d)?)\s+#\d+",
    re.IGNORECASE,
)


class NoAutocloseKeywords:
    """Forbid GitHub auto-close phrases in commit messages.

    Rule:
        git log subjects and bodies must not match fix/close/resolve
        plus a hash-number issue citation. rng= narrows the scan to
        <rng>..HEAD: rng is a full 40-hex commit SHA, must be an
        ancestor of HEAD, and a bad anchor is ERROR.

    Why:
        Agent-written trailers close issues by accident; the message
        is the SSOT that GitHub will act on.

    Proven in:
        git log format subject+body scanned with one regex.

    Not this:
        Not a ban on citing issues in code comments.
    """

    id = "no-autoclose-keywords-in-commits"
    tier = "A"
    kind = "gate"
    scope = "global"
    proven_in = ()
    confidence = "inferred"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, rng=None):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self.rng = rng

    def _state(self, findings, examined_n):
        if findings:
            return State.FAIL
        if examined_n < self.min_surface:
            return State.VACUOUS
        return State.PASS

    def check(self, ws):
        if ws.is_shallow():
            findings = [Finding(
                self.id, "<git>", "shallow",
                message="shallow clone; history is incomplete; "
                        "use fetch-depth: 0",
            )]
            return Result(
                self.id, State.FAIL, examined_n=1,
                skipped_n=ws.skipped_n, findings=findings,
            )
        error = anchor_error(ws, self.rng)
        if error:
            return Result(
                self.id, State.ERROR, examined_n=0,
                skipped_n=ws.skipped_n, diagnostic=error,
            )
        range_spec = f"{self.rng}..HEAD" if self.rng else None
        try:
            text = ws.git_log(fmt="%s%n%b%n%x1e", rng=range_spec)
        except RuntimeError as exc:
            return Result(
                self.id, State.ERROR, examined_n=0,
                skipped_n=ws.skipped_n, diagnostic=str(exc),
            )
        records = [block.strip() for block in text.split("\x1e") if block.strip()]
        findings = []
        examined_n = len(records)
        for block in records:
            hit = _RX.search(block)
            if hit:
                findings.append(
                    Finding(self.id, "<commit>", hit.group(0),
                            message=f"autoclose: {hit.group(0)}")
                )
        return Result(
            self.id, self._state(findings, examined_n),
            examined_n=examined_n, skipped_n=ws.skipped_n, findings=findings,
            measured=anchor_measure(ws, self.rng),
        )

    def plants(self, ws):
        yield Plant(
            label="fixes",
            planted_ws=FakeWorkspace(
                files={"a.py": "x = 1\n"},
                git_log_text="Fixes #12\n\x1e",
            ),
            expected=(self.id, "<commit>", "Fixes #12"),
        )

    def fixture(self, kit):
        return FakeWorkspace(
            files={"a.py": "x = 1\n"},
            git_log_text="tighten the parser\n\x1e",
        )
