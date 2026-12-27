"""injected-clock check."""
from ratch import rules
import ast

from ratch.check import Plant
from ratch.checks import (
    budget_missing_finding, budget_stale_finding, match_globs, path_scopes,
    sample_path,
)
from ratch.result import Finding, MeasuredValue, MState, Result, State, verdict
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
        Default reads, per module. time: time, time_ns, monotonic,
        monotonic_ns, perf_counter, perf_counter_ns, process_time,
        process_time_ns, thread_time, thread_time_ns, clock_gettime,
        clock_gettime_ns, sleep, ctime, gmtime, localtime, asctime,
        strftime. asyncio: sleep. datetime: now, utcnow, today.
        A call on one of them is a finding anchored module.attribute
        with its source line; every hit is reported once, ordered by
        source position. A bare attribute read, such as an assignment
        or a default argument, is a finding too; a store such as
        time.time = fake is not.
        Bindings come from absolute imports only: aliases and
        from-imports count, relative and star imports do not, an
        unaliased import a.b binds the name a to module a, and an
        aliased one keeps the whole dotted path. Imports under an if
        TYPE_CHECKING guard do not run, while an else branch still
        counts. from datetime import date or datetime binds
        date.today() and datetime.now(); datetime.datetime.now()
        resolves only when the receiver module is exactly datetime.
        clock.sleep and SYSTEM_CLOCK.monotonic are the seam, not a
        leak.
        Arity: strftime reads the clock only with one positional
        argument, no star argument and no keywords; ctime, gmtime,
        localtime and asctime only with no arguments and no keywords;
        a bare read of any of the five is still a finding. time.sleep
        and asyncio.sleep with a single argument holding a literal
        numeric zero (0, 0.0, a signed zero, positional or the sole
        keyword) yield execution instead of reading a clock; False,
        0j and a second argument stay reads.
        extra_time_attrs= / extra_dt_attrs= take "module.name" specs
        and union into the module before the last dot; a spec with no
        dot lands in time, or in datetime for extra_dt_attrs=.
        Defaults are never replaced.
        budgets={path: n} pins a file to exactly n clock reads (n >= 1);
        more or fewer is a finding (raise or lower the budget), a budget
        for an unexamined path is missing, and no budget is written by the
        check.
        Arming: clock_paths=None arms on any tracked *.py defining
        class Clock; clock_paths= arms on any listed path that exists
        and skips that class scan. clock_path (clock.py by default)
        and every clock_paths entry exempt a file by exact path or by
        a "/" prefixed suffix. paths= limits which modules are
        examined, and examined_n below min_surface is VACUOUS. An
        unarmed check reports NOT_APPLICABLE with examined_n=0 and a
        measured note "unarmed: no Clock seam"; require_armed=True reports
        VACUOUS with examined_n=0; budgets= configured without an armed
        seam FAIL (the pins cannot be verified); an unparseable *.py is
        forwarded either way, so the runner fails the gate before
        NOT_APPLICABLE is honored.

    Why:
        Tests and production must share one clock; a raw now() call
        makes time uninjectable.

    Proven in:
        AST scan over resolved time, asyncio and datetime imports,
        matching calls and attribute reads in source order.

    Not this:
        Not a ban on datetime.timedelta. Not a ban on Clock.sleep.
        Not a requirement to invent a Clock where none exists. Not a
        report of np.datetime64("now"), pd.Timestamp.now(),
        loop.time(), getattr(time, "time")(), __import__("time"),
        datetime.date(2020, 1, 1).today(), or an unaliased dotted call
        such as import a.b then a.b.sleep(). Not a report of
        clock_settime, mktime, or another monotonic-based function
        with variadic arity. Not a report of a bare name read such as
        read = time after from time import time.
    """

    id = "injected-clock"
    kind = "gate"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, clock_path="clock.py",
                 clock_paths=None, paths=None,
                 extra_time_attrs=(), extra_dt_attrs=(),
                 require_armed=False, budgets=None):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self.require_armed = require_armed
        self.extra_time_attrs = tuple(extra_time_attrs)
        self.extra_dt_attrs = tuple(extra_dt_attrs)
        self.clock_path = clock_path
        self.clock_paths = None if clock_paths is None else tuple(clock_paths)
        self.paths = None if paths is None else tuple(paths)
        self.budgets = {}
        for path, cap in (budgets or {}).items():
            if getattr(path, "expires", None) is not None:
                raise ValueError(
                    "until() is not supported on budget paths; "
                    "wrap the budget cap"
                )
            if (not isinstance(cap, int) or isinstance(cap, bool)
                    or cap < 1):
                raise ValueError("budgets must be positive ints")
            self.budgets[str(path)] = cap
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

    def _clock_ok(self, path):
        entries = (
            (self.clock_path,) if self.clock_paths is None
            else self.clock_paths
        )
        return any(
            path == entry or path.endswith("/" + entry)
            for entry in entries
        )

    def _file_findings(self, path, hits):
        budget = self.budgets.get(path)
        if budget is None:
            return [
                Finding(self.id, path, anchor, line=line,
                        message=f"raw time: {anchor}")
                for anchor, line in hits
            ]
        if len(hits) > budget:
            return [Finding(
                self.id, path, "over-budget", count=len(hits),
                message=f"{len(hits)} clock reads > budget {budget}",
            )]
        if len(hits) < budget:
            return [budget_stale_finding(
                self.id, path,
                f"{len(hits)} clock reads < budget {budget}; lower it",
            )]
        return []

    def config(self):
        attrs = [
            (module, name)
            for module, names in self.attrs.items()
            for name in names
        ]
        return {
            "clock_path": self.clock_path if self.clock_paths is None else None,
            "clock_paths": (
                None if self.clock_paths is None else sorted(self.clock_paths)
            ),
            "paths": None if self.paths is None else sorted(self.paths),
            "clock_attrs": rules.superset(attrs),
            "require_armed": rules.at_least(
                self.require_armed, order=(False, True),
            ),
        }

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
            measured = MeasuredValue(
                value="unarmed: no Clock seam",
                state=MState.ABSENT,
                source="clock_seam",
                measured_at=ws.now(),
            )
            if self.budgets:
                findings = [
                    Finding(
                        self.id, path, "missing",
                        message="budget requires an armed clock seam",
                    )
                    for path in sorted(self.budgets)
                ]
                return Result(
                    self.id, State.FAIL, examined_n=0,
                    skipped_n=ws.skipped_n,
                    unparseable_n=ws.unparseable_n, findings=findings,
                    measured=measured,
                )
            state = (
                State.VACUOUS if self.require_armed
                else State.NOT_APPLICABLE
            )
            return Result(
                self.id, state, examined_n=0,
                skipped_n=ws.skipped_n,
                unparseable_n=ws.unparseable_n, findings=[],
                measured=measured,
            )
        findings = []
        examined_n = 0
        seen = set()
        for path, tree in trees:
            if self._clock_ok(path) or not match_globs(path, self.paths):
                continue
            examined_n += 1
            seen.add(path)
            hits = _time_hits(tree, self.attrs)
            findings.extend(self._file_findings(path, hits))
        for path in self.budgets:
            if path not in seen:
                findings.append(budget_missing_finding(self.id, path))
        return Result(
            self.id, verdict(findings, examined_n, self.min_surface),
            examined_n=examined_n, skipped_n=ws.skipped_n,
            unparseable_n=ws.unparseable_n, findings=findings,
        )

    def exemptions(self):
        return [
            ("budget", path, cap)
            for path, cap in sorted(self.budgets.items())
        ]

    def _seam_path(self):
        if self.clock_paths is not None:
            if not self.clock_paths:
                raise ValueError("clock_paths is empty; cannot self-test")
            return self.clock_paths[0]
        return self.clock_path

    def _budget_files(self):
        files = {}
        for path, cap in self.budgets.items():
            if self._clock_ok(path):
                raise ValueError("clock seam path cannot carry a budget")
            if not match_globs(path, self.paths):
                raise ValueError("budget path is outside paths scope")
            files[path] = "import time\n" + "now = time.time()\n" * cap
        return files

    def _base_files(self):
        seam = self._seam_path()
        files = {seam: "class Clock:\n    pass\n"}
        files.update(self._budget_files())
        return seam, files

    def scopes(self):
        return path_scopes(self.paths)

    def plants(self, ws):
        seam, files = self._base_files()
        path = sample_path(self.paths, tuple(self.budgets), suffix=".py")
        if self._clock_ok(path):
            raise ValueError("no non-seam module available for self-test")
        files[path] = "import time\nnow = time.time()\n"
        yield Plant(
            label="raw-time",
            planted_ws=FakeWorkspace(files=files),
            expected=(self.id, path, "time.time"),
        )
        captured = dict(files)
        captured[path] = "import time\nread = time.time\n"
        yield Plant(
            label="captured-clock",
            planted_ws=FakeWorkspace(files=captured),
            expected=(self.id, path, "time.time"),
        )
        async_files = dict(files)
        async_files[path] = (
            "import asyncio\n"
            "async def wait():\n"
            "    await asyncio.sleep(1)\n"
        )
        yield Plant(
            label="raw-async-sleep",
            planted_ws=FakeWorkspace(files=async_files),
            expected=(self.id, path, "asyncio.sleep"),
        )

    def fixture(self, kit):
        _seam, files = self._base_files()
        path = sample_path(self.paths, tuple(self.budgets), suffix=".py")
        if self._clock_ok(path):
            raise ValueError("no non-seam module available for self-test")
        files[path] = "x = 1\n"
        return FakeWorkspace(files=files)
