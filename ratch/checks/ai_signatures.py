"""No-AI-signatures check."""
from __future__ import annotations

import re

from ratch.check import Plant
from ratch.checks import anchor_error, anchor_measure
from ratch.result import Finding, Result, State
from ratch.testing import FakeWorkspace


def _log_text(commits):
    """Render commits exactly as ws.git_log(fmt=...) would: each commit is
    ``sha\\0an\\0ae\\0cn\\0ce\\0body\\0`` and git joins records with ``\\n``."""
    recs = ["\x00".join(c) + "\x00" for c in commits]
    return "\n".join(recs) + "\n"


class NoAiSignatures:
    """Forbid AI-attribution shapes anywhere in the full commit history.

    Rule:
        No commit message or committer/author identity, across the entire
        reachable history, may match any configured attribution shape.
        rng= narrows the scan to <rng>..HEAD: rng is a full 40-hex commit
        SHA, must be an ancestor of HEAD, and a bad anchor is ERROR. The
        default None scans the whole history. allow=() holds regexes
        matched (case-insensitive) against the line containing a hit; a
        matching line is dropped (per line), while a mixed commit with an
        allowed line and a non-allowed line still fails. identity_allow=()
        holds regexes fullmatched against author/committer name/email
        lines (commit identity fields) only; a matching identity line is
        dropped, while message-body hits still fail unless allow= matches
        the line. A name-only entry does not suppress an email-line hit and
        counts as stale; allow the identity field line that carries the
        hit. fail_stale=True requires every allow= regex (and every
        identity_allow= regex) to suppress at least one hit line in the
        scanned range; unused entries FAIL (path <allow>, anchor the
        pattern). Liveness is over the scanned range only: with rng= a
        pre-range allow is stale, and history is immutable so this mostly
        catches typos. Shallow early-returns skip stale checks. exemptions()
        exposes allow= as allow_regex and identity_allow= as
        identity_allow_regex for exemption-growth.

    Why:
        An AI attribution trailer or bot identity is a provenance leak that
        survives squash and rebase; only a scan of the whole history proves
        its absence, and a shallow clone that hides history must not read as
        clean.

    Proven in:
        A full-history scan of attribution trailers (Co-Authored-By,
        Generated with, Assisted by, robot glyph, noreply addresses);
        a shallow clone must not read as clean.

    Not this:
        Not a judgment on who or what wrote the code. Only fixed attribution
        SHAPES are rejected; authorship, naming, and content are untouched.
        A broad allow regex (for example all @users.noreply.github.com)
        reopens the gap; prefer exact identities. A shallow clone fails by
        design, so fetch-depth: 0 is required in CI.
    """

    id = "no-ai-signatures"
    kind = "gate"
    tolerates_unparseable = False

    def __init__(self, patterns=(
        r"Co-Authored-By:",
        r"Generated with",
        r"Assisted by",
        "\N{ROBOT FACE}",
        r"[\w.+-]+@users\.noreply\.[\w.]+",
    ), min_surface=1, sources=("log",), files=(), rng=None, allow=(),
            fail_stale=False, identity_allow=()):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.patterns = tuple(patterns)
        self.min_surface = min_surface
        self.sources = tuple(sources)
        self.files = tuple(files)
        self.rng = rng
        self.allow = tuple(allow)
        self.identity_allow = tuple(identity_allow)
        if self.identity_allow and "log" not in self.sources:
            raise ValueError("identity_allow requires sources containing log")
        self.fail_stale = fail_stale
        self._allow = tuple(re.compile(p, re.IGNORECASE) for p in self.allow)
        self._identity = tuple(
            re.compile(p, re.IGNORECASE) for p in self.identity_allow
        )

    def _state(self, findings, examined_n):
        if findings:
            return State.FAIL
        if examined_n < self.min_surface:
            return State.VACUOUS
        return State.PASS

    def _is_shallow(self, ws):
        return ws.is_shallow()

    def _scan(self, haystack, path, prefix, findings, used, identity_used,
              identity_lines):
        for pattern in self.patterns:
            rx = re.compile(pattern, re.IGNORECASE)
            hit = False
            for match in rx.finditer(haystack):
                start = haystack.rfind("\n", 0, match.start()) + 1
                end = haystack.find("\n", match.start())
                if end == -1:
                    end = len(haystack)
                line = haystack[start:end]
                line_index = haystack.count("\n", 0, start)
                allowed = [
                    i for i, a in enumerate(self._allow) if a.search(line)
                ]
                identity = []
                if line_index < identity_lines:
                    identity = [
                        i for i, a in enumerate(self._identity)
                        if a.fullmatch(line)
                    ]
                if allowed or identity:
                    for i in allowed:
                        used[i] = True
                    for i in identity:
                        identity_used[i] = True
                    continue
                hit = True
            if hit:
                anchor = f"{prefix}:{pattern}"
                findings.append(
                    Finding(self.id, path, anchor,
                            message=f"provenance leak {anchor}")
                )

    def check(self, ws):
        findings = []
        examined_n = 0
        if self._is_shallow(ws):
            findings.append(
                Finding(self.id, "<git>", "shallow",
                        message="shallow clone; history is incomplete; "
                                "use fetch-depth: 0")
            )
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
        used = [False] * len(self._allow)
        identity_used = [False] * len(self._identity)
        if "log" in self.sources:
            range_spec = f"{self.rng}..HEAD" if self.rng else None
            try:
                raw = ws.git_log(
                    fmt="%H%x00%an%x00%ae%x00%cn%x00%ce%x00%B%x00",
                    rng=range_spec,
                )
            except RuntimeError as exc:
                return Result(
                    self.id, State.ERROR, examined_n=0,
                    skipped_n=ws.skipped_n, diagnostic=str(exc),
                )
            fields = raw.split("\x00")
            for i in range(0, len(fields) - 5, 6):
                sha = fields[i].strip()
                an, ae, cn, ce, body = fields[i + 1:i + 6]
                examined_n += 1
                haystack = "\n".join([an, ae, cn, ce, body])
                self._scan(
                    haystack, "<commit>", sha[:9], findings, used,
                    identity_used, 4,
                )
        if "tags" in self.sources:
            proc = ws.run([
                "git", "for-each-ref", "refs/tags",
                "--format=%(refname)%x00%(contents)",
            ])
            blob = proc.stdout or ""
            if blob.strip():
                examined_n += 1
                self._scan(
                    blob, "<tag>", "tag", findings, used,
                    identity_used, 0,
                )
        if "files" in self.sources:
            tracked = set(ws.tracked_files())
            for path in self.files:
                if path not in tracked:
                    continue
                examined_n += 1
                self._scan(
                    ws.read(path), path, path, findings, used,
                    identity_used, 0,
                )
        if self.fail_stale:
            for i, pattern in enumerate(self.allow):
                if not used[i]:
                    findings.append(
                        Finding(self.id, "<allow>", pattern,
                                message=f"stale allow: {pattern}")
                    )
            for i, pattern in enumerate(self.identity_allow):
                if not identity_used[i]:
                    findings.append(
                        Finding(self.id, "<allow>", pattern,
                                message=f"stale identity_allow: {pattern}")
                    )
        return Result(
            self.id, self._state(findings, examined_n),
            examined_n=examined_n, skipped_n=ws.skipped_n,
            unparseable_n=0, findings=findings,
            measured=anchor_measure(
                ws, self.rng if "log" in self.sources else None,
            ),
        )

    def exemptions(self):
        entries = [("allow_regex", p) for p in self.allow]
        entries.extend(
            ("identity_allow_regex", p) for p in self.identity_allow
        )
        return entries

    def plants(self, ws):
        sha = "0f1e2d3c4b5a6978"
        bot = "".join(["c", "l", "a", "u", "d", "e"])  # vendor token, never typed whole
        body = f"feat: thing\n\nCo-Authored-By: {bot} <{bot}-bot@example.test>\n"
        planted = FakeWorkspace(
            files={"ok.py": "x = 1\n"},
            git_log_text=_log_text([(sha, "Dev", "dev@example.test",
                                     "Dev", "dev@example.test", body)]),
        )
        yield Plant(
            label="commit:co-authored-by",
            planted_ws=planted,  # type: ignore[arg-type]
            expected=(self.id, "<commit>", f"{sha[:9]}:Co-Authored-By:"),
        )

    def fixture(self, kit):
        return FakeWorkspace(
            files={"clean.py": "x = 1\n"},
            git_log_text=_log_text([("feedface12345678", "Dev", "dev@example.test",
                                     "Dev", "dev@example.test", "feat: initial\n")]),
        )
