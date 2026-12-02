"""injected-clock check."""
import ast

from ratch.check import Plant
from ratch.checks import match_globs
from ratch.result import Finding, Result, State
from ratch.testing import FakeWorkspace

_DEFAULT_ATTRS = {
    "time": frozenset({
        "time", "time_ns",
        "monotonic", "monotonic_ns",
        "perf_counter", "perf_counter_ns",
        "process_time", "process_time_ns",
        "thread_time", "thread_time_ns",
        "clock_gettime", "clock_gettime_ns",
        "sleep",
        "ctime", "gmtime", "localtime", "asctime", "strftime",
    }),
    "asyncio": frozenset({"sleep"}),
    "datetime": frozenset({"now", "utcnow", "today"}),
}

_ZERO_SLEEP_MODULES = frozenset({"time", "asyncio"})
_NO_ARG_READS = frozenset({"ctime", "gmtime", "localtime", "asctime"})


def _is_zero_number(node):
    if isinstance(node, ast.UnaryOp) and isinstance(
        node.op, (ast.UAdd, ast.USub)
    ):
        node = node.operand
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, (int, float))
        and not isinstance(node.value, bool)
        and node.value == 0
    )


def _is_zero_sleep(call):
    if len(call.args) == 1 and not call.keywords:
        return _is_zero_number(call.args[0])
    if not call.args and len(call.keywords) == 1:
        return _is_zero_number(call.keywords[0].value)
    return False


def _arity_allows(module, attr, call):
    if attr == "sleep" and module in _ZERO_SLEEP_MODULES:
        return not _is_zero_sleep(call)
    if module != "time":
        return True
    if attr == "strftime":
        return (
            len(call.args) == 1
            and not isinstance(call.args[0], ast.Starred)
            and not call.keywords
        )
    if attr in _NO_ARG_READS:
        return not call.args and not call.keywords
    return True


def _split_spec(spec, default_module):
    module, _, name = spec.rpartition(".")
    if not module:
        return (default_module, spec)
    return (module, name)


def _has_clock_class(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "Clock":
            return True
    return False


def _is_type_checking(test):
    if isinstance(test, ast.Name):
        return test.id == "TYPE_CHECKING"
    if isinstance(test, ast.Attribute):
        return test.attr == "TYPE_CHECKING"
    return False


def _collect_imports(node, guarded, out):
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        if not guarded:
            out.append(node)
        return
    if isinstance(node, ast.If) and _is_type_checking(node.test):
        for inner in node.body:
            _collect_imports(inner, True, out)
        for inner in node.orelse:
            _collect_imports(inner, guarded, out)
        return
    for child in ast.iter_child_nodes(node):
        _collect_imports(child, guarded, out)


def _bindings(tree):
    imports = []
    _collect_imports(tree, False, imports)
    out = {}
    for node in imports:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    local, module = alias.asname, alias.name
                else:
                    local = module = alias.name.split(".")[0]
                out.setdefault(local, set()).add(("mod", module))
            continue
        if node.level or not node.module:
            continue
        for alias in node.names:
            if alias.name == "*":
                continue
            out.setdefault(alias.asname or alias.name, set()).add(
                ("from", node.module, alias.name)
            )
    return out


def _resolved_hits(func, binds, attrs):
    hits = set()
    if isinstance(func, ast.Name):
        for bind in binds.get(func.id, ()):
            if bind[0] == "from" and bind[2] in attrs.get(bind[1], ()):
                hits.add((bind[1], bind[2]))
        return hits
    if not isinstance(func, ast.Attribute):
        return hits
    if isinstance(func.value, ast.Name):
        for bind in binds.get(func.value.id, ()):
            if bind[0] == "mod" and func.attr in attrs.get(bind[1], ()):
                hits.add((bind[1], func.attr))
            elif (
                bind[0] == "from"
                and bind[1] == "datetime"
                and bind[2] in ("date", "datetime")
                and func.attr in attrs.get("datetime", ())
            ):
                hits.add(("datetime", func.attr))
        return hits
    if not isinstance(func.value, ast.Attribute):
        return hits
    if not isinstance(func.value.value, ast.Name):
        return hits
    if func.value.attr not in ("date", "datetime"):
        return hits
    for bind in binds.get(func.value.value.id, ()):
        if bind == ("mod", "datetime") and func.attr in attrs.get("datetime", ()):
            hits.add(("datetime", func.attr))
    return hits


def _time_hits(tree, attrs):
    binds = _bindings(tree)
    matched = set()
    hits = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        resolved = _resolved_hits(node.func, binds, attrs)
        if resolved:
            matched.add(id(node.func))
        for module, attr in sorted(resolved):
            if not _arity_allows(module, attr, node):
                continue
            hits.append((node, f"{module}.{attr}"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Attribute):
            continue
        if not isinstance(node.ctx, ast.Load) or id(node) in matched:
            continue
        for module, attr in sorted(_resolved_hits(node, binds, attrs)):
            hits.append((node, f"{module}.{attr}"))
    hits.sort(key=lambda hit: (hit[0].lineno, hit[0].col_offset))
    return [(anchor, node.lineno) for node, anchor in hits]


class InjectedClock:
    """Confine raw time reads when a Clock type exists.

    Rule:
        Default: if any tracked *.py defines class Clock, other modules
        must not call bound stdlib time.time / sleep or datetime.now /
        today except clock_path. Import aliases and from-imports count.
        clock.sleep / SYSTEM_CLOCK.monotonic are the wait/time seam,
        not a leak. extra_time_attrs= / extra_dt_attrs= extend the Call
        sets (strftime is time-module only). from datetime import date
        is bound, so date.today() is a default leak. clock_paths= arms
        only when those files exist; paths= then limits which modules
        are confined. This repo uses the default (no Clock type → PASS).

    Why:
        Tests and production must share one clock; a raw now() call
        makes time uninjectable.

    Proven in:
        AST Call scan after resolving time/datetime bindings.

    Not this:
        Not a ban on datetime.timedelta. Not a ban on Clock.sleep.
        Not a requirement to invent a Clock where none exists.
    """

    id = "injected-clock"
    tier = "A"
    kind = "gate"
    scope = "global"
    proven_in = ()
    confidence = "inferred"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, clock_path="clock.py",
                 clock_paths=None, paths=None,
                 extra_time_attrs=(), extra_dt_attrs=(),
                 require_armed=False):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self.require_armed = require_armed
        self.clock_path = clock_path
        self.clock_paths = None if clock_paths is None else tuple(clock_paths)
        self.paths = None if paths is None else tuple(paths)
        attrs = {module: set(names) for module, names in _DEFAULT_ATTRS.items()}
        for spec in extra_time_attrs:
            module, name = _split_spec(spec, "time")
            attrs.setdefault(module, set()).add(name)
        for spec in extra_dt_attrs:
            module, name = _split_spec(spec, "datetime")
            attrs.setdefault(module, set()).add(name)
        self.attrs = {
            module: frozenset(names) for module, names in attrs.items()
        }

    def _state(self, findings, examined_n):
        if findings:
            return State.FAIL
        if examined_n < self.min_surface:
            return State.VACUOUS
        return State.PASS

    def _clock_ok(self, path):
        entries = (
            (self.clock_path,) if self.clock_paths is None
            else self.clock_paths
        )
        return any(
            path == entry or path.endswith("/" + entry)
            for entry in entries
        )

    def check(self, ws):
        trees = []
        found_clock = False
        tracked = list(ws.tracked_files())
        if self.clock_paths is not None:
            found_clock = any(self._clock_ok(p) for p in tracked)
        for path in tracked:
            if not path.endswith(".py"):
                continue
            tree = ws.ast(path)
            if tree is None:
                continue
            trees.append((path, tree))
            if self.clock_paths is None and _has_clock_class(tree):
                found_clock = True
        if not found_clock:
            # The runner re-derives the shipped state from examined_n, so a
            # required seam with nothing armed must report zero examined
            # modules; reporting the parseable count would fold back to PASS.
            n = 0 if self.require_armed else len(trees)
            return Result(
                self.id, self._state([], n),
                examined_n=n, skipped_n=ws.skipped_n,
                unparseable_n=ws.unparseable_n, findings=[],
            )
        findings = []
        examined_n = 0
        for path, tree in trees:
            if self._clock_ok(path) or not match_globs(path, self.paths):
                continue
            examined_n += 1
            hits = _time_hits(tree, self.attrs)
            for anchor, line in hits:
                findings.append(
                    Finding(self.id, path, anchor, line=line,
                            message=f"raw time: {anchor}")
                )
        return Result(
            self.id, self._state(findings, examined_n),
            examined_n=examined_n, skipped_n=ws.skipped_n,
            unparseable_n=ws.unparseable_n, findings=findings,
        )

    def plants(self, ws):
        files = {
            "clock.py": "class Clock:\n    pass\n",
            "app.py": "import time\nnow = time.time()\n",
        }
        yield Plant(
            label="raw-time",
            planted_ws=FakeWorkspace(files=files),
            expected=(self.id, "app.py", "time.time"),
        )
        yield Plant(
            label="captured-clock",
            planted_ws=FakeWorkspace(files={
                "clock.py": "class Clock:\n    pass\n",
                "app.py": "import time\nread = time.time\n",
            }),
            expected=(self.id, "app.py", "time.time"),
        )
        yield Plant(
            label="raw-async-sleep",
            planted_ws=FakeWorkspace(files={
                "clock.py": "class Clock:\n    pass\n",
                "app.py": (
                    "import asyncio\n"
                    "async def wait():\n"
                    "    await asyncio.sleep(1)\n"
                ),
            }),
            expected=(self.id, "app.py", "asyncio.sleep"),
        )

    def fixture(self, kit):
        return FakeWorkspace(files={
            "clock.py": "class Clock:\n    pass\n",
            "app.py": "x = 1\n",
        })
