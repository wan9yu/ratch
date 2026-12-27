"""No-AI-signatures check."""
from __future__ import annotations

from ratch import rules

import re

from ratch.check import Plant
from ratch.checks import anchor_error, anchor_measure
from ratch.result import Finding, MeasuredValue, MState, Result, State, verdict
from ratch.testing import FakeWorkspace


def _log_text(commits):
    """Render commits exactly as ws.git_log(fmt=...) would: each commit is
    ``sha\\0an\\0ae\\0cn\\0ce\\0body\\0`` and git joins records with ``\\n``."""
    recs = ["\x00".join(c) + "\x00" for c in commits]
    return "\n".join(recs) + "\n"


def _literal_from_regex(pattern):
    text = pattern
    if text.startswith("^"):
        text = text[1:]
    if text.endswith("$"):
        text = text[:-1]
    text = re.sub(r"\\s[*+?]?", " ", text)
    text = re.sub(r"\\w[*+?]?", "a", text)
    text = re.sub(r"\\d[*+?]?", "0", text)
    text = re.sub(r"\\([\[\]\.\-\+\?\(\)\|\^\$\\\/:])", r"\1", text)
    text = re.sub(r"\.\*|\.\+", "Bot", text)
    if not text or any(ord(ch) < 32 for ch in text):
        return None
    return text.strip() or None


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
        catches typos. A valid full-SHA rng..HEAD with zero commits and no
        other examined surface returns NOT_APPLICABLE with measured
        "0 commits in range" and skips fail_stale; symbolic "HEAD" is not a
        valid rng (ERROR). Shallow early-returns skip stale checks.
        exemptions() exposes allow= as allow_regex and identity_allow= as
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
            fail_stale=True, identity_allow=()):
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

    def config(self):
        return {
            "patterns": rules.superset(self.patterns),
            "sources": rules.superset(self.sources),
            "files": rules.superset(self.files),
            "rng": self.rng,
            "fail_stale": rules.at_least(
                self.fail_stale, order=(False, True),
            ),
        }

    def check(self, ws):
        findings = []
        examined_n = 0
        index_view = getattr(ws, "view", "worktree") == "index"
        if not index_view:
            if self._is_shallow(ws):
                findings.append(Finding(
                    self.id, "<git>", "shallow",
                    message="shallow clone; history is incomplete; "
                            "use fetch-depth: 0",
                ))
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
        log_commit_count = 0
        pending_message = getattr(ws, "pending_message", None)
        if index_view and pending_message is not None:
            examined_n += 1
            self._scan(
                pending_message, "<pending>", "pending", findings, used,
                identity_used, 0,
            )
            identity = ws.commit_identity() or {}
            name = str(identity.get("name", ""))
            email = str(identity.get("email", ""))
            if name or email:
                examined_n += 1
                haystack = "\n".join([name, email, name, email])
                self._scan(
                    haystack, "<identity>", "identity", findings, used,
                    identity_used, 4,
                )
        if "log" in self.sources and not index_view:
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
                log_commit_count += 1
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
        if index_view:
            history_note = (
                "history scan skipped in index view; "
                "CI enforces committed history"
            )
            if pending_message is not None:
                state = State.FAIL if findings else State.PASS
                return Result(
                    self.id, state,
                    examined_n=examined_n, skipped_n=ws.skipped_n,
                    unparseable_n=0, findings=findings,
                    diagnostic=history_note,
                )
            if "log" in self.sources and examined_n == 0:
                return Result(
                    self.id, State.NOT_APPLICABLE, examined_n=0,
                    skipped_n=ws.skipped_n, findings=[],
                    diagnostic=history_note,
                )
            state = (
                State.FAIL if findings else
                State.PASS if "log" in self.sources else
                verdict(findings, examined_n, self.min_surface)
            )
            return Result(
                self.id, state,
                examined_n=examined_n, skipped_n=ws.skipped_n,
                unparseable_n=0, findings=findings,
                diagnostic=history_note if "log" in self.sources else "",
            )
        if (
            "log" in self.sources
            and self.rng is not None
            and log_commit_count == 0
            and examined_n == 0
        ):
            return Result(
                self.id, State.NOT_APPLICABLE, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
                measured=MeasuredValue(
                    value=f"range {self.rng}..HEAD: 0 commits in range",
                    state=MState.MEASURED, source="git_log",
                    measured_at=ws.now(),
                ),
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
            self.id, verdict(findings, examined_n, self.min_surface),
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

    def scopes(self):
        return [("files", value) for value in self.files]

    def _allowed_samples(self):
        samples = [
            "Co-Authored-By: Bot <bot@example.test>",
            "Generated with Tool",
            "Assisted by Tool",
            "🤖 Bot <bot@example.test>",
        ]
        allowed = []
        for pattern in self.allow:
            rx = re.compile(pattern, re.IGNORECASE)
            literal = _literal_from_regex(pattern)
            candidates = list(samples)
            if literal:
                candidates.extend([
                    literal,
                    f"Co-Authored-By: {literal}",
                    f"Co-Authored-By: Bot <{literal}@example.test>",
                    f"Generated with {literal}",
                    f"Assisted by {literal}",
                    f"🤖 {literal}",
                ])
            for line in candidates:
                if rx.search(line) and any(
                    re.compile(p, re.IGNORECASE).search(line)
                    for p in self.patterns
                ):
                    allowed.append(line)
                    break
            else:
                raise ValueError(
                    "cannot synthesize a hit line suppressed by allow "
                    f"{pattern!r}; use sample_limited(instance, reason)"
                )
        identities = []
        for pattern in self.identity_allow:
            rx = re.compile(pattern, re.IGNORECASE)
            literal = _literal_from_regex(pattern)
            candidates = [
                "actions@users.noreply.github.com",
                "bot@users.noreply.github.com",
                "bot@example.test",
            ]
            if literal and "@" in literal:
                candidates.append(literal)
            for email in candidates:
                if rx.fullmatch(email) and any(
                    re.compile(p, re.IGNORECASE).search(email)
                    for p in self.patterns
                ):
                    identities.append(email)
                    break
            else:
                raise ValueError(
                    "cannot synthesize an identity line fullmatched by "
                    f"identity_allow {pattern!r}; "
                    "use sample_limited(instance, reason)"
                )
        return allowed, identities

    def _hit_sample(self, suppressed):
        samples = [
            "Co-Authored-By: Bot <bot@example.test>",
            "Generated with Tool",
            "Assisted by Tool",
            "🤖 Bot <bot@example.test>",
            "bot@users.noreply.github.com",
        ]
        for pattern in self.patterns:
            literal = _literal_from_regex(pattern)
            if literal:
                samples.append(literal)
                samples.append(f"Co-Authored-By: {literal}")
        for line in samples:
            for pattern in self.patterns:
                rx = re.compile(pattern, re.IGNORECASE)
                if not rx.search(line):
                    continue
                if suppressed:
                    return line, pattern
                if any(
                    re.compile(a, re.IGNORECASE).search(line)
                    for a in self.allow
                ):
                    continue
                return line, pattern
        raise ValueError(
            "no un-suppressed hit sample can be synthesized; "
            "use sample_limited(instance, reason)"
        )

    def _self_test_build(self):
        if not self.patterns:
            raise ValueError("no patterns to self-test")
        allowed, identities = self._allowed_samples()
        if self.fail_stale and self.identity_allow and not identities:
            raise ValueError("identity_allow could not be satisfied")
        use_log = "log" in self.sources
        use_files = "files" in self.sources and bool(self.files)
        if not use_log and not use_files:
            raise ValueError(
                "configured sources have no synthesizable log/files surface; "
                "use sample_limited(instance, reason)"
            )
        return allowed, identities, use_log, use_files

    def _log_text(self, body_lines, identity=None):
        sha = "0f1e2d3c4b5a6978"
        email = identity or "dev@example.test"
        body = "feat: thing\n\n" + "\n".join(body_lines) + "\n"
        return sha, _log_text([(
            sha, "Dev", email, "Dev", email, body,
        )])

    def plants(self, ws):
        allowed, identities, use_log, use_files = self._self_test_build()
        line, pattern = self._hit_sample(suppressed=False)
        if use_log:
            sha, log_text = self._log_text([line], identity=None)
            planted = FakeWorkspace(
                files={"ok.py": "x = 1\n"},
                git_log_text=log_text,
            )
            yield Plant(
                label="commit:hit",
                planted_ws=planted,
                expected=(self.id, "<commit>", f"{sha[:9]}:{pattern}"),
            )
        if use_files:
            path = self.files[0]
            yield Plant(
                label="files:hit",
                planted_ws=FakeWorkspace(files={path: line + "\n"}),
                expected=(self.id, path, f"{path}:{pattern}"),
            )

    def fixture(self, kit):
        allowed, identities, use_log, use_files = self._self_test_build()
        icon = identities[0] if identities else None
        body_lines = list(allowed)
        files = {}
        if use_log:
            if identities:
                sha = "0f1e2d3c4b5a6978"
                commits = []
                for ident in identities:
                    body = "feat: thing\n\n" + "\n".join(body_lines) + "\n"
                    commits.append((
                        sha, "Dev", ident, "Dev", ident, body,
                    ))
                log_text = _log_text(commits)
            else:
                _sha, log_text = self._log_text(body_lines, identity=icon)
        else:
            log_text = ""
        if use_files:
            path = self.files[0]
            if allowed:
                files[path] = "\n".join(allowed) + "\n"
            else:
                files[path] = "clean = 1\n"
        files.setdefault("clean.py", "x = 1\n")
        ws = FakeWorkspace(files=files, git_log_text=log_text)
        if self.fail_stale and self.identity_allow and icon is None:
            raise ValueError("identity_allow fixtures not synthesized")
        return ws
