"""No-forbidden-literal check."""
from __future__ import annotations

import re

from ratch.check import Plant
from ratch.checks import anchor_error, anchor_measure, match_globs, sample_path
from ratch.result import Finding, Result, State
from ratch.testing import FakeWorkspace


def _sample_for(pattern):
    parts = []
    i = 0
    while i < len(pattern):
        if pattern[i] == "[" and i + 2 < len(pattern) and pattern[i + 2] == "]":
            parts.append(pattern[i + 1])
            i += 3
        else:
            parts.append(pattern[i])
            i += 1
    return "".join(parts)


class NoForbiddenLiteral:
    """Forbid a fixed set of author-tool literals anywhere they can leak.

    Rule:
        No tracked file content, tracked filename, or commit identity may
        match any configured forbidden pattern. patterns=() is idle:
        VACUOUS, no scan. A consumer must pass its own set.
        exclude_paths= skips content and filename vectors for those
        globs; commit vectors are still scanned. commit="HEAD" (default)
        scans git config identity plus, in worktree views, the HEAD commit
        author/committer/subject/body via git log (HEAD view already
        carries HEAD fields in commit_identity; index view keeps config
        identity only, so a bad HEAD does not block commit --amend).
        commit="history" scans every commit in rng..HEAD (or all reachable
        commits when rng=None) with anchors <sha>:<field>:<value>, skips
        history in index view, keeps config identity in worktree only and
        skips commit_identity in HEAD view to avoid duplicate HEAD fields;
        a shallow clone FAILs, an invalid/non-ancestor rng is ERROR.
        commit=None disables every commit vector (config identity and HEAD
        commit) and does not count a commit surface in examined_n; rng is
        only accepted with commit="history".

    Why:
        An author-tool literal in shipped content, a path, or a commit trailer
        is a provenance leak that no reviewer reliably catches by eye; a
        machine can prove its absence on every commit.

    Proven in:
        A three-vector scan (content, filename, HEAD commit) used in
        production repositories before this library; the banned token
        is written with a bracket break so the guard never spells it.

    Not this:
        Not a style or taste rule. Not a shipped product-name ban.
        Naming, wording, and intent are untouched; only an exact pattern
        match across three mechanical vectors is rejected.
    """

    id = "no-forbidden-literal"
    kind = "gate"
    tolerates_unparseable = False

    def __init__(self, patterns=(), min_surface=1, exclude_paths=(),
                 commit: str | None = "HEAD", rng=None):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        if commit not in ("HEAD", "history", None):
            raise ValueError(
                "commit must be 'HEAD', 'history' or None"
            )
        if rng is not None and commit != "history":
            raise ValueError("rng requires commit='history'")
        self.patterns = tuple(patterns)
        self.min_surface = min_surface
        self.exclude_paths = tuple(exclude_paths)
        self.commit = commit
        self.rng = rng

    def _state(self, findings, examined_n):
        if findings:
            return State.FAIL
        if examined_n < self.min_surface:
            return State.VACUOUS
        return State.PASS

    def _scan_fields(self, fields, compiled, findings, prefix=""):
        for field, value in fields.items():
            if field == "body" and isinstance(value, str):
                value = value.rstrip("\n")
            for pattern, rx in compiled:
                if rx.search(str(value)):
                    anchor = f"{prefix}{field}:{value}"
                    findings.append(
                        Finding(self.id, "<commit>", anchor,
                                message=f"commit {anchor}")
                    )

    def check(self, ws):
        if not self.patterns:
            return Result(
                self.id, State.VACUOUS, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
            )
        tracked = ws.tracked_files()
        cached = ws.view == "index"
        head = ws.view == "HEAD"
        compiled = [
            (pattern, re.compile(pattern)) for pattern in self.patterns
        ]
        findings = []
        for pattern, rx in compiled:
            for path, line, text in ws.git_grep(pattern, cached=cached, head=head):
                if match_globs(path, self.exclude_paths):
                    continue
                anchor = " ".join(text.split())
                findings.append(
                    Finding(self.id, path, anchor, line=line,
                            message=f"content: {anchor}")
                )
            for path in tracked:
                if match_globs(path, self.exclude_paths):
                    continue
                if rx.search(path):
                    findings.append(
                        Finding(self.id, path, path, message=f"filename: {path}")
                    )
        measured = None
        if self.commit == "history":
            if ws.view != "index":
                measured = anchor_measure(ws, self.rng)
                if ws.is_shallow():
                    findings.append(Finding(
                        self.id, "<git>", "shallow",
                        message="shallow clone; history is incomplete; "
                                "use fetch-depth: 0",
                    ))
                else:
                    error = anchor_error(ws, self.rng)
                    if error:
                        return Result(
                            self.id, State.ERROR, examined_n=0,
                            skipped_n=ws.skipped_n, findings=[],
                            diagnostic=error,
                        )
                    range_spec = f"{self.rng}..HEAD" if self.rng else None
                    try:
                        raw = ws.git_log(
                            fmt="%H%x00%an%x00%ae%x00%cn%x00%ce%x00%s%x00%b%x00",
                            rng=range_spec,
                        )
                    except RuntimeError as exc:
                        return Result(
                            self.id, State.ERROR, examined_n=0,
                            skipped_n=ws.skipped_n, findings=[],
                            diagnostic=str(exc),
                        )
                    fields = raw.split("\x00")
                    for i in range(0, len(fields) - 6, 7):
                        sha = fields[i].strip()
                        if not sha:
                            continue
                        an, ae, cn, ce, subject, body = fields[i + 1:i + 7]
                        self._scan_fields(
                            {
                                "author_name": an,
                                "author_email": ae,
                                "committer_name": cn,
                                "committer_email": ce,
                                "subject": subject,
                                "body": body,
                            },
                            compiled, findings, prefix=f"{sha[:9]}:",
                        )
            if ws.view != "HEAD":
                self._scan_fields(
                    dict(ws.commit_identity()), compiled, findings,
                )
        elif self.commit == "HEAD":
            self._scan_fields(
                dict(ws.commit_identity()), compiled, findings,
            )
            if ws.view == "worktree":
                raw = ws.git_log(
                    fmt="%an%x00%ae%x00%cn%x00%ce%x00%s%x00%b",
                    extra=["-1"],
                )
                if raw.strip():
                    parts = raw.rstrip("\n").split("\x00", 5)
                    if len(parts) == 6:
                        an, ae, cn, ce, subject, body = parts
                        self._scan_fields(
                            {
                                "author_name": an,
                                "author_email": ae,
                                "committer_name": cn,
                                "committer_email": ce,
                                "subject": subject,
                                "body": body,
                            },
                            compiled, findings,
                        )
        commit_surface = 0
        if self.commit is not None:
            if self.commit == "history" and ws.view == "index":
                commit_surface = 0
            else:
                commit_surface = 1
        examined_n = len(tracked) + commit_surface
        return Result(
            self.id, self._state(findings, examined_n),
            examined_n=examined_n, skipped_n=ws.skipped_n,
            unparseable_n=0, findings=findings, measured=measured,
        )

    def exemptions(self):
        return [
            ("exclude_paths", glob) for glob in self.exclude_paths
        ]


    def plants(self, ws):
        for pattern in self.patterns:
            sample = _sample_for(pattern)
            content_path = sample_path(
                None, self.exclude_paths, suffix=".py",
            )
            yield Plant(
                label=f"content:{pattern}",
                planted_ws=FakeWorkspace(files={content_path: sample + "\n"}),
                expected=(self.id, content_path, sample),
            )
            fname = f"planted/{sample}_helper.py"
            if match_globs(fname, self.exclude_paths):
                fname = sample_path(
                    None, self.exclude_paths,
                    suffix=f"_{sample}_helper.py",
                )
            yield Plant(
                label=f"filename:{pattern}",
                planted_ws=FakeWorkspace(files={fname: "x = 1\n"}),
                expected=(self.id, fname, fname),
            )
            if self.commit == "history":
                sha = "0f1e2d3c4b5a6978"
                subject = f"add {sample}"
                yield Plant(
                    label=f"history:{pattern}",
                    planted_ws=FakeWorkspace(
                        files={"ok.py": "x = 1\n"},
                        identity={"name": "Dev",
                                  "email": "dev@example.test"},
                        git_log_text=(
                            f"{sha}\x00Dev\x00dev@example.test\x00"
                            "Dev\x00dev@example.test\x00"
                            f"{subject}\x00\x00\n"
                        ),
                    ),
                    expected=(self.id, "<commit>",
                              f"{sha[:9]}:subject:{subject}"),
                )
            elif self.commit == "HEAD":
                email = sample + "@example.test"
                yield Plant(
                    label=f"commit:{pattern}",
                    planted_ws=FakeWorkspace(
                        files={"ok.py": "x = 1\n"},
                        identity={"name": "Dev", "email": email,
                                  "subject": "init", "body": ""},
                    ),
                    expected=(self.id, "<commit>", f"email:{email}"),
                )
                head_subject = f"add {sample}"
                yield Plant(
                    label=f"head:{pattern}",
                    planted_ws=FakeWorkspace(
                        files={"ok.py": "x = 1\n"},
                        identity={"name": "Dev",
                                  "email": "dev@example.test"},
                        git_log_text=(
                            "Dev\x00dev@example.test\x00Dev\x00"
                            f"dev@example.test\x00{head_subject}\x00\n"
                        ),
                    ),
                    expected=(self.id, "<commit>",
                              f"subject:{head_subject}"),
                )

    def fixture(self, kit):
        return FakeWorkspace(
            files={"clean.py": "x = 1\n"},
            identity={"name": "Dev", "email": "dev@example.test",
                      "subject": "init", "body": ""},
        )
