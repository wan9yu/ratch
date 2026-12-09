"""BDD test-naming check."""
from __future__ import annotations

import ast
import io
import tokenize

from ratch.check import Plant
from ratch.checks import is_test_py
from ratch.result import Finding, Result, State
from ratch.testing import FakeWorkspace


def _header_ends(text):
    """Map each def line to the line holding its header colon."""
    ends = {}
    depth = 0
    def_line = None
    async_line = None
    try:
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        for token in tokens:
            if def_line is None:
                if token.type == tokenize.NAME:
                    if token.string == "def":
                        def_line = async_line or token.start[0]
                        async_line = None
                    elif token.string == "async":
                        async_line = token.start[0]
                    else:
                        async_line = None
                elif token.type not in (
                    tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE,
                    tokenize.INDENT, tokenize.DEDENT,
                ):
                    async_line = None
                continue
            if token.type != tokenize.OP:
                continue
            if token.string in "([{":
                depth += 1
            elif token.string in ")]}":
                depth -= 1
            elif token.string == ":" and depth == 0:
                ends[def_line] = token.start[0]
                def_line = None
    except (tokenize.TokenError, IndentationError):
        return ends
    return ends


def _shape_ok(blank_blocks, node, lines, header_end):
    if not blank_blocks:
        return True
    blocks, blanks = _body_shape(node, lines, header_end)
    return blocks == blank_blocks and blanks == blank_blocks - 1


def _is_bdd_name(name, prefix, require_when):
    if prefix and not name.startswith(prefix):
        return None
    if not prefix and name.startswith("test_"):
        return False
    if "_should_" not in name:
        return False
    if require_when and "_when_" not in name:
        return False
    return "or" not in name.split("_")


def _body_shape(node, lines, header_end):
    """Return (blocks, blank lines) between a def body's statements."""
    blocks = 1
    blanks = 0
    prev_end = header_end
    for stmt in node.body:
        start = min(
            [stmt.lineno]
            + [dec.lineno for dec in getattr(stmt, "decorator_list", [])]
        )
        gap = [
            line for line in lines[prev_end:start - 1] if not line.strip()
        ]
        if gap:
            blocks += 1
            blanks += len(gap)
        prev_end = stmt.end_lineno or stmt.lineno
    return blocks, blanks


class BddTestConventions:
    """Require BDD test names in tracked test modules.

    Rule:
        In tracked tests/*.py, selected top-level defs must contain
        _should_ and _when_ and must not use or as a snake_case segment.
        prefix="" (this repo) inspects every public def and forbids a
        test_ prefix. prefix="test_" inspects only that prefix (helpers
        are ignored). blank_blocks=3 requires exactly three blocks
        split by exactly two blank lines, one per gap: given, when,
        then. Fewer blocks, more blocks, a doubled gap or a stray blank
        line fails. blank_blocks=0 skips body shape. A blank line inside
        a multi-line string or bracket expression is not a separator.
        require_when=True (default) also requires the _when_ condition
        clause; False accepts subject_should_outcome names.
        forbid_comment_labels=() is idle; a nonempty tuple flags a
        standalone `# label` line.

    Why:
        A test name that reads as a sentence is the readable spec; a
        machine can prove the shape so pytest collection and review
        share one convention.

    Proven in:
        A test name reads as subject_should_outcome_when_condition,
        with no test_ prefix and no or segment. require_when=False
        accepts subject_should_outcome. Exactly two blank lines
        split the body into given, when and then. Standalone comment
        labels are optional.

    Not this:
        Not a requirement on private helpers. Not a ban on tokens that
        merely contain the letters o-r (error, format). Not a change to
        pytest python_functions.
    """

    id = "bdd-test-conventions"
    tier = "A"
    kind = "gate"
    scope = "global"
    proven_in = ()
    confidence = "inferred"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, prefix="", blank_blocks=3,
                 forbid_comment_labels=(), require_when=True):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self.prefix = prefix
        self.blank_blocks = blank_blocks
        self.require_when = require_when
        self.forbid_comment_labels = frozenset(
            label.lower() for label in forbid_comment_labels
        )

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
            if not is_test_py(path):
                continue
            examined_n += 1
            tree = ws.ast(path)
            if tree is None:
                continue
            lines = ws.read(path).splitlines()
            header_ends = _header_ends(ws.read(path))
            for node in tree.body:
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                name = node.name
                if name.startswith("_"):
                    continue
                verdict = _is_bdd_name(name, self.prefix, self.require_when)
                if verdict is None:
                    continue
                if not verdict:
                    findings.append(
                        Finding(self.id, path, name,
                                message=f"bdd name: {name}")
                    )
                    continue
                if not _shape_ok(
                    self.blank_blocks, node, lines,
                    header_ends.get(node.lineno, node.lineno),
                ):
                    findings.append(
                        Finding(self.id, path, name,
                                message=f"bdd shape: {name}")
                    )
            for line in lines:
                token = line.strip()
                if not token.startswith("#"):
                    continue
                label = token[1:].strip().lower()
                if label in self.forbid_comment_labels:
                    findings.append(
                        Finding(self.id, path, label,
                                message=f"bdd label: {label}")
                    )
        return Result(
            self.id, self._state(findings, examined_n),
            examined_n=examined_n, skipped_n=ws.skipped_n,
            unparseable_n=ws.unparseable_n, findings=findings,
        )

    def plants(self, ws):
        yield Plant(
            label="test-prefix",
            planted_ws=FakeWorkspace(
                files={"tests/t.py": "def test_foo():\n    pass\n"}
            ),
            expected=(self.id, "tests/t.py", "test_foo"),
        )
        yield Plant(
            label="or-segment",
            planted_ws=FakeWorkspace(
                files={"tests/t.py": "def foo_should_pass_or_fail_when_x():\n    pass\n"}
            ),
            expected=(self.id, "tests/t.py", "foo_should_pass_or_fail_when_x"),
        )
        body = "\n".join(f"    a{i} = {i}" for i in range(6))
        yield Plant(
            label="dense-body",
            planted_ws=FakeWorkspace(
                files={"tests/t.py": f"def foo_should_bar_when_baz():\n{body}\n"}
            ),
            expected=(self.id, "tests/t.py", "foo_should_bar_when_baz"),
        )
        loose = (
            "    x = 1\n\n    y = 2\n\n    assert x\n\n    assert y\n"
        )
        yield Plant(
            label="loose-body",
            planted_ws=FakeWorkspace(
                files={
                    "tests/t.py":
                        f"def foo_should_bar_when_baz():\n{loose}"
                }
            ),
            expected=(self.id, "tests/t.py", "foo_should_bar_when_baz"),
        )
        wide = "    x = 1\n\n\n    y = 2\n\n    assert x\n"
        yield Plant(
            label="wide-gap",
            planted_ws=FakeWorkspace(
                files={
                    "tests/t.py":
                        f"def foo_should_bar_when_baz():\n{wide}"
                }
            ),
            expected=(self.id, "tests/t.py", "foo_should_bar_when_baz"),
        )

    def fixture(self, kit):
        return FakeWorkspace(
            files={"tests/t.py": (
                "def foo_should_bar_when_baz():\n"
                "    x = 1\n\n"
                "    y = 2\n\n"
                "    assert x\n"
            )}
        )
