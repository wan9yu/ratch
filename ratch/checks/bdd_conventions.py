"""BDD test-naming check."""
from __future__ import annotations

from ratch import rules

import ast
import io
import tokenize

from ratch.check import Plant
from ratch.checks import in_test_scope, path_scopes, sample_path
from ratch.result import Finding, Result, State, verdict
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


def _is_string_expr(stmt):
    return (
        isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Constant)
        and isinstance(stmt.value.value, str)
    )


def _real_statements(node):
    return [stmt for stmt in node.body if not _is_string_expr(stmt)]


def _code_lines(node, lines, header_end):
    end = node.end_lineno or node.lineno
    skip = set()
    for stmt in node.body:
        if _is_string_expr(stmt):
            last = stmt.end_lineno or stmt.lineno
            skip.update(range(stmt.lineno, last + 1))
    total = 0
    for lineno in range(header_end + 1, end + 1):
        if lineno in skip:
            continue
        line = lines[lineno - 1]
        if line.strip() and not line.strip().startswith("#"):
            total += 1
    return total


def _grouped_blocks(statements, lines):
    blocks = 1
    prev_end = statements[0].end_lineno or statements[0].lineno
    for stmt in statements[1:]:
        start = min(
            [stmt.lineno]
            + [dec.lineno for dec in getattr(stmt, "decorator_list", [])]
        )
        gap = [
            line for line in lines[prev_end:start - 1]
            if not line.strip()
        ]
        if gap:
            blocks += 1
        prev_end = stmt.end_lineno or stmt.lineno
    return blocks


def _grouped_ok(grouped_over, node, lines, header_end):
    lines_min, statements_min = grouped_over
    real = _real_statements(node)
    if len(real) < statements_min:
        return True
    if _code_lines(node, lines, header_end) < lines_min:
        return True
    return _grouped_blocks(real, lines) >= 2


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


def _decorator_name(dec):
    target = dec.func if isinstance(dec, ast.Call) else dec
    if isinstance(target, ast.Attribute):
        return target.attr
    if isinstance(target, ast.Name):
        return target.id
    return ""


def _fixture_decorated(node):
    return any(
        _decorator_name(dec) == "fixture" for dec in node.decorator_list
    )


_LIFECYCLE = frozenset({
    "setup_module", "teardown_module", "setup_function", "teardown_function",
    "setup_class", "teardown_class", "setup_method", "teardown_method",
    "asyncSetUp", "asyncTearDown", "asyncSetUpClass", "asyncTearDownClass",
    "setUp", "tearDown", "setUpClass", "tearDownClass", "setUpModule",
    "tearDownModule", "setup", "teardown",
})


def _iter_test_nodes(tree):
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            yield from _iter_class_nodes(node)


def _iter_class_nodes(cls):
    for node in cls.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            yield from _iter_class_nodes(node)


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
        In tracked tests/*.py, selected top-level defs and methods of
        Test* classes must contain _should_ and _when_ and must not use
        or as a snake_case segment. Fixture-decorated defs, xunit
        lifecycle hooks and conftest.py are skipped. prefix="" (this
        repo) inspects every other public def and forbids a test_ prefix.
        prefix="test_" inspects only that prefix (helpers are ignored).
        blank_blocks=3 requires exactly three blocks split by exactly two
        blank lines, one per gap: given, when, then. Fewer blocks, more
        blocks, a doubled gap or a stray blank line fails.
        blank_blocks=0 skips body shape. A blank line inside a multiline
        string or bracket expression is not a separator.
        grouped_over=(lines, statements) enables grouped mode instead of
        exact blank_blocks (requires blank_blocks=0; both thresholds are
        positive ints). Standalone string-expression docstrings are
        excluded from the statement count, code-line count and grouped
        block gaps (a blank line after a docstring is not grouping). When
        a body has at least lines code lines (non-blank, non-comment-only)
        and at least statements top-level statements, at least two
        blank-separated blocks are required; doubled gaps are allowed in
        grouped mode.
        require_when=True (default) also requires the _when_ condition
        clause; False accepts subject_should_outcome names.
        forbid_comment_labels=() is idle; a nonempty tuple flags a
        standalone `# label` line. paths=None checks test modules
        (is_test_py); paths replaces that scope; exclude_paths subtracts.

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
        pytest python_functions. Not import-alias resolution for fixture
        decorators. Not helper classes (only Test*); public helpers in
        Test* need an _ prefix or prefix="test_". Not a quality or naming
        judgment: shape, not quality. Grouped mode does not require
        exactly three blocks and allows doubled gaps.
    """

    id = "bdd-test-conventions"
    kind = "gate"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, prefix="", blank_blocks=3,
                 forbid_comment_labels=(), require_when=True, paths=None,
                 exclude_paths=(), grouped_over=None):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        if grouped_over is not None:
            try:
                pair = tuple(grouped_over)
            except TypeError as exc:
                raise ValueError(
                    "grouped_over must be (lines, statements)"
                ) from exc
            if len(pair) != 2 or any(
                not isinstance(value, int) or isinstance(value, bool)
                or value < 1 for value in pair
            ):
                raise ValueError(
                    "grouped_over must be (lines, statements) positive ints"
                )
            if blank_blocks != 0:
                raise ValueError("grouped_over requires blank_blocks=0")
            grouped_over = pair
        self.min_surface = min_surface
        self.prefix = prefix
        self.blank_blocks = blank_blocks
        self.require_when = require_when
        self.paths = None if paths is None else tuple(paths)
        self.exclude_paths = tuple(exclude_paths)
        self.grouped_over = grouped_over
        self.forbid_comment_labels = frozenset(
            label.lower() for label in forbid_comment_labels
        )

    def config(self):
        return {
            "prefix": self.prefix,
            "blank_blocks": self.blank_blocks,
            "forbid_comment_labels": rules.superset(self.forbid_comment_labels),
            "require_when": rules.at_least(self.require_when, order=(False, True)),
            "paths": None if self.paths is None else sorted(self.paths),
            "grouped_over": None if self.grouped_over is None else list(self.grouped_over),
        }

    def check(self, ws):
        findings = []
        examined_n = 0
        for path in ws.tracked_files():
            if path.rsplit("/", 1)[-1] == "conftest.py":
                continue
            if not in_test_scope(path, self.paths, self.exclude_paths):
                continue
            examined_n += 1
            tree = ws.ast(path)
            if tree is None:
                continue
            lines = ws.read(path).splitlines()
            header_ends = _header_ends(ws.read(path))
            for node in _iter_test_nodes(tree):
                name = node.name
                if name.startswith("_") or name in _LIFECYCLE:
                    continue
                if _fixture_decorated(node):
                    continue
                name_verdict = _is_bdd_name(name, self.prefix, self.require_when)
                if name_verdict is None:
                    continue
                if not name_verdict:
                    findings.append(
                        Finding(self.id, path, name, line=node.lineno,
                                message=f"bdd name: {name}")
                    )
                    continue
                header_end = header_ends.get(node.lineno, node.lineno)
                if self.grouped_over is not None:
                    ok = _grouped_ok(
                        self.grouped_over, node, lines, header_end,
                    )
                else:
                    ok = _shape_ok(self.blank_blocks, node, lines, header_end)
                if not ok:
                    findings.append(
                        Finding(self.id, path, name, line=node.lineno,
                                message=f"bdd shape: {name}")
                    )
            for lineno, line in enumerate(lines, start=1):
                token = line.strip()
                if not token.startswith("#"):
                    continue
                label = token[1:].strip().lower()
                if label in self.forbid_comment_labels:
                    findings.append(
                        Finding(self.id, path, label, line=lineno,
                                message=f"bdd label: {label}")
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


    def scopes(self):
        return path_scopes(self.paths)

    def _self_test_path(self):
        return sample_path(self.paths, self.exclude_paths, suffix=".py")

    def _base_name(self, base):
        return f"{self.prefix}{base}" if self.prefix else base

    def _shape_body(self, blocks):
        lines = []
        for index in range(max(1, blocks)):
            if index:
                lines.append("")
            lines.append(f"    a{index} = {index}")
        return "\n".join(lines)

    def plants(self, ws):
        path = self._self_test_path()
        prefix_bad = f"{self.prefix}foo" if self.prefix else "test_foo"
        yield Plant(
            label="test-prefix",
            planted_ws=FakeWorkspace(
                files={path: f"def {prefix_bad}():\n    pass\n"}
            ),
            expected=(self.id, path, prefix_bad),
        )
        or_name = self._base_name("foo_should_pass_or_fail_when_x")
        yield Plant(
            label="or-segment",
            planted_ws=FakeWorkspace(
                files={path: f"def {or_name}():\n    pass\n"}
            ),
            expected=(self.id, path, or_name),
        )
        shape_name = self._base_name("foo_should_bar_when_baz")
        if self.grouped_over is not None:
            lines_min, statements_min = self.grouped_over
            count = max(lines_min, statements_min, 1)
            dense = "\n".join(f"    a{i} = {i}" for i in range(count))
            yield Plant(
                label="ungrouped-body",
                planted_ws=FakeWorkspace(
                    files={path: f"def {shape_name}():\n{dense}\n"}
                ),
                expected=(self.id, path, shape_name),
            )
        elif self.blank_blocks:
            if self.blank_blocks >= 2:
                dense = "\n".join(
                    f"    a{i} = {i}"
                    for i in range(max(2, self.blank_blocks + 1))
                )
                yield Plant(
                    label="dense-body",
                    planted_ws=FakeWorkspace(
                        files={path: f"def {shape_name}():\n{dense}\n"}
                    ),
                    expected=(self.id, path, shape_name),
                )
            too_many = self._shape_body(self.blank_blocks + 1)
            yield Plant(
                label="too-many-blocks",
                planted_ws=FakeWorkspace(
                    files={path: f"def {shape_name}():\n{too_many}\n"}
                ),
                expected=(self.id, path, shape_name),
            )
        if self.forbid_comment_labels:
            label = str(next(iter(sorted(self.forbid_comment_labels)))).strip().lower()
            yield Plant(
                label="forbidden-label",
                planted_ws=FakeWorkspace(files={
                    path: (
                        f"def {shape_name}():\n"
                        "    x = 1\n\n"
                        f"    # {label}\n"
                    ),
                }),
                expected=(self.id, path, label),
            )

    def fixture(self, kit):
        path = self._self_test_path()
        shape_name = self._base_name("foo_should_bar_when_baz")
        if self.grouped_over is not None:
            lines_min, statements_min = self.grouped_over
            count = max(lines_min, statements_min, 1)
            one = "\n".join(f"    a{i} = {i}" for i in range(count))
            body = f"{one}\n\n{one}"
        elif self.blank_blocks:
            body = self._shape_body(self.blank_blocks)
        else:
            body = "    a0 = 0"
        line = f"def {shape_name}():\n{body}\n"
        if self.forbid_comment_labels:
            for label in self.forbid_comment_labels:
                if f"# {str(label).strip().lower()}" in line.lower():
                    raise ValueError("cannot synthesize fixture with banned label")
        return FakeWorkspace(files={path: line})
