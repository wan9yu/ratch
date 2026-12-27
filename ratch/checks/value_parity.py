"""value-parity check."""
from ratch import rules
import re

from ratch.check import Plant
from ratch.checks import compile_pin
from ratch.result import Finding, Result, State, verdict
from ratch.testing import FakeWorkspace


def _pin_pair(value, label, multiline=False, allow_selector=True):
    if isinstance(value, (str, bytes)):
        raise ValueError(
            f"{label} must be (path, pattern) or (path, pattern, "
            "{'first': bool})"
        )
    try:
        items = list(value)
    except TypeError as exc:
        raise ValueError(
            f"{label} must be (path, pattern) or (path, pattern, "
            "{'first': bool})"
        ) from exc
    if len(items) not in (2, 3):
        raise ValueError(
            f"{label} must be (path, pattern) or (path, pattern, "
            "{'first': bool})"
        )
    path, pattern = items[0], items[1]
    first = False
    if len(items) == 3:
        if not allow_selector:
            raise ValueError(
                f"{label} does not accept a selector"
            )
        selector = items[2]
        if not isinstance(selector, dict) or set(selector) - {"first"}:
            raise ValueError(
                f"{label} selector must be {{'first': bool}}"
            )
        if "first" in selector and not isinstance(selector["first"], bool):
            raise ValueError(f"{label} selector first must be bool")
        first = bool(selector.get("first", False))
    compiled = compile_pin(path, pattern)
    if multiline:
        path, rx = compiled
        compiled = (path, re.compile(rx.pattern, rx.flags | re.MULTILINE))
    path, rx = compiled
    return (path, rx, first)

class ValueParity:
    """Pin one source capture to target captures across tracked files.

    Rule:
        source=(path, regex) is matched line by line and must match
        exactly once in the file with one capture group; a missing source
        file, zero or multiple matches, or an empty capture is ERROR.
        Every targets=((path, regex), ...) entry is checked: a missing
        target file, no match, or an empty capture is FAIL, and every
        captured value must equal the source value (all target matches
        are compared by default). An optional third target selector
        (path, regex, {"first": True}) compares only the first match
        (missing still FAIL; anchor appends :first; {"first": False}
        behaves as the default; source does not accept a selector).
        multiline=False (default) matches target regexes
        line by line; multiline=True matches them against the whole file
        with re.MULTILINE (source stays line-wise unique), includes the
        pattern in multiline anchors, and sets Finding.line from the
        capture position. examined_n counts targets checked; empty
        targets is VACUOUS; source=None and targets=() is idle (VACUOUS).

    Why:
        A version or count copied into several files drifts silently; a
        machine can prove each capture still equals the single source.

    Proven in:
        Line-wise regex captures from one source pinned to every target
        file; a mismatch fails and a broken source is ERROR.

    Not this:
        Not a template renderer and not a writer. Not a YAML or TOML
        parser. Not allow_missing: a missing target is a finding.
        Regexes must carry one capture group. Plants assume the sample
        shapes (line-wise version/__version__; multiline
        name="pkg"/version="1.0.0"); arbitrary regexes are covered by
        check tests.
    """

    id = "value-parity"
    kind = "gate"
    tolerates_unparseable = False
    self_test = "sample"
    self_test_reason = (
        "arbitrary regexes cannot be synthesized; plants cover the sample "
        "shape only"
    )

    def __init__(self, min_surface=1, source=None, targets=(),
                 multiline=False):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self.multiline = multiline
        self.source = None if source is None else _pin_pair(
            source, "source", allow_selector=False,
        )
        self.targets = tuple(
            _pin_pair(target, "target", multiline=multiline)
            for target in targets
        )

    @staticmethod
    def _captures(rx, text, multiline=False, first=False):
        captures = []
        if multiline:
            for match in rx.finditer(text):
                value = match.group(1)
                pos = match.start(1) if value is not None else match.start()
                line = text.count("\n", 0, pos) + 1
                captures.append((value, line))
        else:
            for lineno, line in enumerate(text.splitlines(), start=1):
                for match in rx.finditer(line):
                    captures.append((match.group(1), lineno))
        return captures[:1] if first else captures

    @staticmethod
    def _anchor(kind, rx, multiline, first=False):
        base = f"{kind}:{rx.pattern}" if multiline else kind
        return f"{base}:first" if first else base

    def config(self):
        targets = []
        for path, rx, first in self.targets:
            masked = re.compile(rx.pattern, rx.flags & ~re.MULTILINE)
            targets.append((path, masked, first))
        return {
            "source": self.source,
            "targets": rules.superset(targets),
            "multiline": rules.at_least(self.multiline, order=(False, True)),
        }

    def check(self, ws):
        if not self.targets:
            return Result(
                self.id, State.VACUOUS, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
            )
        tracked = set(ws.tracked_files())
        if self.source is None:
            return Result(
                self.id, State.ERROR, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
                diagnostic="source is not configured",
            )
        source_path, source_rx = self.source[0], self.source[1]
        if source_path not in tracked:
            return Result(
                self.id, State.ERROR, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
                diagnostic=f"source missing: {source_path}",
            )
        source_captures = self._captures(
            source_rx, ws.read(source_path), multiline=False,
        )
        values = [value for value, _line in source_captures]
        if len(values) != 1:
            return Result(
                self.id, State.ERROR, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
                diagnostic=(
                    f"source pattern matched {len(values)} times: "
                    f"{source_path}"
                ),
            )
        value = values[0]
        if value is None:
            return Result(
                self.id, State.ERROR, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
                diagnostic=f"source capture missing: {source_path}",
            )
        findings = []
        examined_n = 0
        for path, rx, first in self.targets:
            examined_n += 1
            if path not in tracked:
                findings.append(
                    Finding(self.id, path,
                            self._anchor(
                                "missing", rx, self.multiline, first,
                            ),
                            message="target missing")
                )
                continue
            target_values = self._captures(
                rx, ws.read(path), multiline=self.multiline, first=first,
            )
            if not target_values or any(
                captured is None for captured, _line in target_values
            ):
                anchor = self._anchor(
                    "missing", rx, self.multiline, first,
                )
                message = "target capture missing"
                if self.multiline:
                    message = f"{message}: {rx.pattern}"
                findings.append(
                    Finding(self.id, path, anchor, message=message)
                )
                continue
            mismatch = next(
                ((captured, line) for captured, line in target_values
                 if captured != value),
                None,
            )
            if mismatch is not None:
                captured, line = mismatch
                findings.append(
                    Finding(
                        self.id, path,
                        self._anchor(
                            "mismatch", rx, self.multiline, first,
                        ),
                        line=line,
                        message=(
                            f"value mismatch: {captured!r} != {value!r}"
                        ),
                    )
                )
        return Result(
            self.id, verdict(findings, examined_n, self.min_surface),
            examined_n=examined_n, skipped_n=ws.skipped_n,
            unparseable_n=0, findings=findings,
        )

    def _sample(self):
        if self.source is None or not self.targets:
            return None
        source_path = self.source[0]
        target_path, target_rx, target_first = self.targets[0]
        if self.multiline:
            source = 'version = "1.0.0"\n'
            ok = 'name = "pkg"\nversion = "1.0.0"\n'
            bad = 'name = "pkg"\nversion = "2.0.0"\n'
            if target_first:
                ok = 'version = "1.0.0"\nversion = "2.0.0"\n'
                bad = 'version = "2.0.0"\nversion = "1.0.0"\n'
        else:
            source = 'version = "1.0.0"\n'
            ok = '__version__ = "1.0.0"\n'
            bad = '__version__ = "2.0.0"\n'
            if target_first:
                ok = (
                    '__version__ = "1.0.0"\n'
                    '__version__ = "2.0.0"\n'
                )
                bad = (
                    '__version__ = "2.0.0"\n'
                    '__version__ = "1.0.0"\n'
                )
        return source_path, target_path, target_rx, target_first, source, ok, bad

    def plants(self, ws):
        sample = self._sample()
        if sample is None:
            return
        (source_path, target_path, rx, first, source, _ok, bad) = sample
        yield Plant(
            label="mismatch",
            planted_ws=FakeWorkspace(files={
                source_path: source,
                target_path: bad,
            }),
            expected=(
                self.id, target_path,
                self._anchor("mismatch", rx, self.multiline, first),
            ),
        )

    def fixture(self, kit):
        sample = self._sample()
        if sample is None:
            return FakeWorkspace(files={})
        source_path, target_path, _rx, _first, source, ok, _bad = sample
        return FakeWorkspace(files={
            source_path: source,
            target_path: ok,
        })
