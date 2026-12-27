"""No-first-person check."""
from __future__ import annotations

from ratch import rules

import re

from ratch.astscan import docstring_expressions
from ratch.check import Plant
from ratch.checks import fence_spans, in_scope, sample_path, path_scopes
from ratch.result import Finding, Result, State, verdict
from ratch.testing import FakeWorkspace


_CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")


def _strip_code(lines):
    """Blank fenced blocks and backtick spans of any run length, keeping lines."""
    fenced = set()
    for start, end, _lang in fence_spans(lines):
        fenced.update(range(start, min(end + 1, len(lines))))
    stripped = []
    for i, line in enumerate(lines):
        if i in fenced:
            stripped.append("")
        else:
            stripped.append(_CODE_SPAN.sub("", line))
    return stripped


class NoFirstPerson:
    """Forbid first-person voice in tracked prose.

    Rule:
        No tracked file matching the configured path globs may contain a
        first-person pronoun: the English words I, we, our, us as whole
        words, or the CJK self-reference 我. paths= selects files
        (match_globs); exclude_paths= subtracts; strip_code=True blanks
        fenced code blocks and inline code spans of any backtick run
        length in .md files before scanning (line numbers hold; blockquotes
        and quoted strings stay). docstrings=True scans only module/class/
        function docstring source segments in .py files (AST), ignoring
        code, comments and ordinary strings; paths=None then defaults to
        ("*.md", "*.py"), otherwise ("*.md",).

    Why:
        First-person voice binds shipped prose to one author's standpoint
        where the project must speak with a single impersonal voice; a
        machine proves the pronoun's absence so no reviewer polices tone
        by eye on every commit.

    Proven in:
        A first-person pronoun scan over record prose (markdown and
        docstrings), with an I/O exemption and optional team-we polarity.

    Not this:
        Not a grammar, clarity, or readability rule. It never rewrites
        prose and never judges style; it rejects only an exact pronoun
        match, and deliberately exempts the "I/O" boundary term and, under
        the allow-team-we polarity, the collective 我们. 我 is a substring
        match: the default flags 我 inside 我们, 我国 and 自我; allow-team-we
        uses 我(?!们). Not a blockquote/quote stripper; no per-path token
        maps (use two instances).
    """

    id = "no-first-person"
    kind = "gate"
    tolerates_unparseable = False

    def __init__(self, polarity="forbid-all", tokens_en=("I", "we", "our", "us"),
                 tokens_cjk=("我",), paths=None, min_surface=1,
                 exclude_paths=(), strip_code=False, docstrings=False):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.polarity = polarity
        self.docstrings = docstrings
        self._paths_explicit = paths is not None
        self._config_paths = None if paths is None else tuple(paths)
        self._raw_tokens_en = tuple(tokens_en)
        self._raw_tokens_cjk = tuple(tokens_cjk)
        if paths is None:
            self.paths = ("*.md", "*.py") if docstrings else ("*.md",)
        else:
            self.paths = tuple(paths)
        self.exclude_paths = tuple(exclude_paths)
        self.strip_code = strip_code
        self.min_surface = min_surface
        # allow-team-we: drop the collective EN pronouns (keep only "I"),
        # and let the CJK builder exempt 我们.
        if polarity == "allow-team-we":
            self.tokens_en = tuple(t for t in tokens_en if t == "I")
        else:
            self.tokens_en = tuple(tokens_en)
        self.tokens_cjk = tuple(tokens_cjk)
        self._en_rx = self._build_en_rx()
        self._cjk_rx = self._build_cjk_rx()

    def _build_en_rx(self):
        if not self.tokens_en:
            return None
        # Self-host critical (blocking, non-weakenable gate): "I" never matches
        # inside the I/O boundary term, and NO re.IGNORECASE — IGNORECASE would
        # bite a lowercase loop variable `i`, `i.e.`, or the acronym `US`.
        # Match only sentence-case forms: I, We/we, Our/our, Us/us.
        parts = ["I(?!/O)" if t == "I"
                 else f"[{t[0].upper()}{t[0]}]{re.escape(t[1:])}"
                 for t in self.tokens_en]
        return re.compile(r"\b(?:" + "|".join(parts) + r")\b")

    def _build_cjk_rx(self):
        if not self.tokens_cjk:
            return None
        parts = []
        for t in self.tokens_cjk:
            if t == "我" and self.polarity == "allow-team-we":
                parts.append("我(?!们)")  # allow the collective 我们
            else:
                parts.append(re.escape(t))
        return re.compile("|".join(parts))

    def _matches(self, line):
        return bool(
            (self._en_rx and self._en_rx.search(line))
            or (self._cjk_rx and self._cjk_rx.search(line))
        )

    def config(self):
        return {
            "polarity": rules.at_least(
                self.polarity, order=("allow-team-we", "forbid-all"),
            ),
            "tokens_en": rules.superset(self._raw_tokens_en),
            "tokens_cjk": rules.superset(self._raw_tokens_cjk),
            "paths": (
                None if self._config_paths is None
                else sorted(self._config_paths)
            ),
            "strip_code": rules.at_least(self.strip_code, order=(True, False)),
            "docstrings": self.docstrings,
        }

    def check(self, ws):
        files = [p for p in ws.tracked_files()
                 if in_scope(p, self.paths, self.exclude_paths)]
        findings = []
        examined_n = 0
        for path in files:
            examined_n += 1
            text = ws.read(path)
            original_lines = text.splitlines()
            if self.docstrings and path.endswith(".py"):
                tree = ws.ast(path)
                if tree is None:
                    continue
                source_lines = re.split(r"\r\n|\r|\n", text)
                for expr in docstring_expressions(tree):
                    start = expr.lineno
                    end = getattr(expr, "end_lineno", None) or start
                    for offset, original in enumerate(
                        source_lines[start - 1:end],
                    ):
                        if not self._matches(original):
                            continue
                        lineno = start + offset
                        anchor = " ".join(original.split())
                        findings.append(
                            Finding(self.id, path, anchor, line=lineno,
                                    message=f"first-person: {anchor}")
                        )
                continue
            if self.strip_code and path.endswith(".md"):
                lines = _strip_code(original_lines)
            else:
                lines = original_lines
            for lineno, (line, original) in enumerate(
                zip(lines, original_lines), start=1,
            ):
                if self._matches(line):
                    anchor = " ".join(original.split())
                    findings.append(
                        Finding(self.id, path, anchor, line=lineno,
                                message=f"first-person: {anchor}")
                    )
        return Result(
            self.id, verdict(findings, examined_n, self.min_surface),
            examined_n=examined_n, skipped_n=ws.skipped_n,
            unparseable_n=ws.unparseable_n, findings=findings,
        )

    def exemptions(self):
        return [
            ("exclude_paths", glob) for glob in self.exclude_paths
        ]


    def _in_scope_samples(self):
        found = False
        for glob in self.paths:
            try:
                if self.docstrings and glob.endswith(".py"):
                    path = sample_path(
                        (glob,), self.exclude_paths, suffix=".py",
                    )
                    kind = "docstring"
                else:
                    path = sample_path((glob,), self.exclude_paths)
                    kind = "plain"
            except ValueError:
                continue
            found = True
            yield kind, glob, path
        if not found:
            raise ValueError(
                f"no in-scope sample for paths={self.paths!r} "
                f"excludes={self.exclude_paths!r}"
            )

    def scopes(self):
        if not self._paths_explicit:
            return []
        return path_scopes(self.paths)

    def plants(self, ws):
        for kind, glob, path in self._in_scope_samples():
            if kind == "docstring":
                for token in self.tokens_en:
                    text = f"Line with {token} here."
                    source = f'def helper():\n    """{text}"""\n'
                    yield Plant(
                        label=f"docstring-en:{token}:{glob}",
                        planted_ws=FakeWorkspace(files={path: source}),
                        expected=(self.id, path, f'"""{text}"""'),
                    )
                for token in self.tokens_cjk:
                    text = f"这一行有{token}字。"
                    source = f'def helper():\n    """{text}"""\n'
                    yield Plant(
                        label=f"docstring-cjk:{token}:{glob}",
                        planted_ws=FakeWorkspace(files={path: source}),
                        expected=(self.id, path, f'"""{text}"""'),
                    )
                continue
            for token in self.tokens_en:
                line = f"Line with {token} here."
                yield Plant(
                    label=f"en:{token}:{glob}",
                    planted_ws=FakeWorkspace(files={path: line + "\n"}),
                    expected=(self.id, path, line),
                )
            for token in self.tokens_cjk:
                line = f"这一行有{token}字。"
                yield Plant(
                    label=f"cjk:{token}:{glob}",
                    planted_ws=FakeWorkspace(files={path: line + "\n"}),
                    expected=(self.id, path, line),
                )

    def fixture(self, kit):
        for kind, _glob, path in self._in_scope_samples():
            if kind == "docstring":
                return FakeWorkspace(files={
                    path: '"""The ratchet turns one way."""\n',
                })
            return FakeWorkspace(files={
                path: "The ratchet turns one way.\n",
            })
        raise AssertionError("unreachable")
