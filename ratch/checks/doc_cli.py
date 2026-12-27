"""doc-cli-examples-valid check."""
from ratch import rules
import argparse
import re
import shlex

from ratch.check import Plant
from ratch.checks import fence_spans, match_globs, sample_path, path_scopes
from ratch.cli import build_parser
from ratch.result import Finding, Result, State, verdict
from ratch.testing import FakeWorkspace


def _quiet(parser):
    """Silence one parser and its subparsers without redirecting stdio."""
    parser._print_message = lambda message, file=None: None
    for action in getattr(parser, "_actions", ()):
        if isinstance(action, argparse._SubParsersAction):
            for sub in action.choices.values():
                _quiet(sub)
    return parser

_SHELL_LANGS = frozenset({"bash", "sh", "shell", "console"})


def _before_operator(rest):
    """Cut at the first unquoted shell operator; drop a preceding fd token."""
    quote = None
    i = 0
    n = len(rest)
    while i < n:
        ch = rest[i]
        if quote is not None:
            if ch == "\\" and quote == '"' and i + 1 < n:
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch in "|&;><":
            before = rest[:i]
            if ch in "<>" and i > 0 and rest[i - 1].isdigit():
                start = i
                while start > 0 and rest[start - 1].isdigit():
                    start -= 1
                if start == 0 or rest[start - 1].isspace():
                    before = rest[:start]
            return before.rstrip()
        i += 1
    return rest


def _join_continuations(lines, first_line=1):
    """Yield (shell logical line, line number) joining continuations."""
    buffered = ""
    buffered_line = first_line
    for offset, raw in enumerate(lines):
        lineno = first_line + offset
        line = raw.strip()
        if not line:
            continue
        if line.startswith("$ "):
            line = line[2:].strip()
        elif line == "$":
            continue
        if line.startswith("#"):
            continue
        if buffered:
            line = buffered + " " + line
            lineno = buffered_line
            buffered = ""
        if line.endswith("\\"):
            if not buffered:
                buffered_line = lineno
            buffered = line[:-1].rstrip()
            continue
        yield line, lineno
    if buffered:
        yield buffered, buffered_line


class DocCliExamplesValid:
    """Require documented ratch invocations to match argparse.

    Rule:
        Every shell-fence command line (bash/sh/shell/console) and, with
        inline=True, every `prog ...` inline code span in selected markdown
        must parse with parser(). Default prog is ratch. Bare and other
        fences are not commands (usage/output blocks). examined_n counts
        extracted commands, not files: zero commands is VACUOUS. paths=None
        scans every tracked .md (this repo's default).

    Why:
        A copied command that argparse would reject is a rotting example;
        the parser is the SSOT.

    Proven in:
        Fence state machine plus inline spans, then parse_args.

    Not this:
        Not execution. Not a check of pip or git commands. Not a markdown
        parser. Not a usage-placeholder special case. Shell comments use
        shlex comments=True (a mid-word # also cuts).
    """

    id = "doc-cli-examples-valid"
    kind = "gate"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, parser=None, prog="ratch", paths=None,
                 inline=True):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self._parser = parser or build_parser
        self.prog = prog
        self.paths = None if paths is None else tuple(paths)
        self.inline = inline

    def _candidates(self, text, lines, tick, prefixes):
        """Return (rest, from_fence, lineno) candidate command strings."""
        candidates = []
        if self.inline:
            for match in tick.finditer(text):
                lineno = text.count("\n", 0, match.start()) + 1
                candidates.append((match.group(1).strip(), False, lineno))
        for start, end, lang in fence_spans(lines):
            if lang not in _SHELL_LANGS:
                continue
            for line, lineno in _join_continuations(
                lines[start + 1:end], first_line=start + 2,
            ):
                for prefix in prefixes:
                    if line.startswith(prefix):
                        candidates.append(
                            (line[len(prefix):], True, lineno)
                        )
                        break
        return candidates

    def config(self):
        parser = getattr(self, "_parser", None)
        return {
            "parser": parser,
            "prog": self.prog,
            "paths": None if self.paths is None else sorted(self.paths),
            "inline": rules.at_least(self.inline, order=(False, True)),
        }

    def check(self, ws):
        parser = _quiet(self._parser())
        tick = re.compile(
            r"`(?:python(?:3)?\s+-m\s+)?"
            + re.escape(self.prog)
            + r"\s+([^`]+)`"
        )
        prefixes = (
            f"python3 -m {self.prog} ",
            f"python -m {self.prog} ",
            f"{self.prog} ",
        )
        findings = []
        examined_n = 0
        for path in ws.tracked_files():
            if not path.endswith(".md"):
                continue
            if not match_globs(path, self.paths):
                continue
            text = ws.read(path)
            for rest, from_fence, lineno in self._candidates(
                text, text.splitlines(), tick, prefixes,
            ):
                rest = rest.strip()
                if from_fence:
                    rest = _before_operator(rest).strip()
                if not rest:
                    continue
                try:
                    argv = shlex.split(rest, comments=True)
                except ValueError:
                    examined_n += 1
                    findings.append(
                        Finding(self.id, path, rest, line=lineno,
                                message=f"unquoted: {rest}")
                    )
                    continue
                if not argv:
                    continue
                examined_n += 1
                try:
                    parser.parse_args(argv)
                except SystemExit as exc:
                    if exc.code in (0, None):
                        continue
                    findings.append(
                        Finding(self.id, path, rest, line=lineno,
                                message=f"unknown {self.prog} argv: {rest}")
                    )
        return Result(
            self.id, verdict(findings, examined_n, self.min_surface),
            examined_n=examined_n, skipped_n=ws.skipped_n, findings=findings,
        )

    def scopes(self):
        return path_scopes(self.paths)

    @staticmethod
    def _parse_status(parser, argv):
        try:
            parser.parse_args(argv)
        except SystemExit as exc:
            return exc.code in (0, None)
        except Exception:
            return False
        return True

    def _clean_command(self):
        parser = _quiet(self._parser())
        for command in (["check"], ["--help"], ["-h"]):
            if self._parse_status(parser, command):
                return command
        return None

    def plants(self, ws):
        path = sample_path(self.paths, (), suffix=".md")
        parser = _quiet(self._parser())
        bad = None
        for candidate in ("frobnicate", "__invalid_command__",
                          "--__invalid_option__"):
            if not self._parse_status(parser, [candidate]):
                bad = candidate
                break
        if bad is None:
            self.self_test = "sample"
            self.self_test_reason = (
                "configured parser accepts all synthesized commands"
            )
            raise ValueError("cannot synthesize a rejected CLI example")
        yield Plant(
            label="bad-verb",
            planted_ws=FakeWorkspace(
                files={
                    path: (
                        "run:\n\n```bash\n"
                        f"{self.prog} {bad}\n```\n"
                    ),
                }
            ),
            expected=(self.id, path, bad),
        )

    def fixture(self, kit):
        path = sample_path(self.paths, (), suffix=".md")
        command = self._clean_command()
        if command is None:
            self.self_test = "sample"
            self.self_test_reason = (
                "configured parser has no synthesizable clean command"
            )
            raise ValueError("cannot synthesize a clean CLI example")
        return FakeWorkspace(
            files={
                path: (
                    "run:\n\n```bash\n"
                    f"{self.prog} {' '.join(command)}\n```\n"
                )
            }
        )
