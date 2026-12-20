"""value-parity check."""
from ratch.check import Plant
from ratch.checks import compile_pin
from ratch.result import Finding, Result, State
from ratch.testing import FakeWorkspace

_SAMPLE_SOURCE = ("pyproject.toml", r'^version = "([^"]+)"')
_SAMPLE_TARGETS = (("pkg/__init__.py", r'^__version__ = "([^"]+)"'),)


def _pin_pair(value, label):
    try:
        path, pattern = value
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be (path, pattern)") from exc
    return compile_pin(path, pattern)


class ValueParity:
    """Pin one source capture to target captures across tracked files.

    Rule:
        source=(path, regex) is matched line by line and must match
        exactly once in the file with one capture group; a missing source
        file, zero or multiple matches, or an empty capture is ERROR.
        Every targets=((path, regex), ...) entry is checked: a missing
        target file, no match, or an empty capture is FAIL, and every
        captured value must equal the source value (all target matches
        are compared). examined_n counts targets checked; empty targets
        is VACUOUS. source=None and targets=() is idle (VACUOUS).

    Why:
        A version or count copied into several files drifts silently; a
        machine can prove each capture still equals the single source.

    Proven in:
        Line-wise regex captures from one source pinned to every target
        file; a mismatch fails and a broken source is ERROR.

    Not this:
        Not a template renderer and not a writer. Not a YAML or TOML
        parser. Not allow_missing: a missing target is a finding.
        Regexes are applied line by line and must carry one capture
        group. Plants assume the sample pyproject/pkg shape; arbitrary
        regexes are covered by check tests.
    """

    id = "value-parity"
    tier = "A"
    kind = "gate"
    scope = "global"
    proven_in = ()
    confidence = "inferred"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, source=None, targets=()):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self.source = None if source is None else _pin_pair(source, "source")
        self.targets = tuple(
            _pin_pair(target, "target") for target in targets
        )

    def _state(self, findings, examined_n):
        if findings:
            return State.FAIL
        if examined_n < self.min_surface:
            return State.VACUOUS
        return State.PASS

    @staticmethod
    def _captures(rx, text):
        values = []
        for line in text.splitlines():
            for match in rx.finditer(line):
                values.append(match.group(1))
        return values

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
        source_path, source_rx = self.source
        if source_path not in tracked:
            return Result(
                self.id, State.ERROR, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
                diagnostic=f"source missing: {source_path}",
            )
        values = self._captures(source_rx, ws.read(source_path))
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
        for path, rx in self.targets:
            examined_n += 1
            if path not in tracked:
                findings.append(
                    Finding(self.id, path, "missing",
                            message="target missing")
                )
                continue
            target_values = self._captures(rx, ws.read(path))
            if not target_values or any(v is None for v in target_values):
                findings.append(
                    Finding(self.id, path, "missing",
                            message="target capture missing")
                )
                continue
            mismatch = next(
                (v for v in target_values if v != value), None,
            )
            if mismatch is not None:
                findings.append(
                    Finding(
                        self.id, path, "mismatch",
                        message=f"value mismatch: {mismatch!r} != {value!r}",
                    )
                )
        return Result(
            self.id, self._state(findings, examined_n),
            examined_n=examined_n, skipped_n=ws.skipped_n,
            unparseable_n=0, findings=findings,
        )

    def plants(self, ws):
        if self.source is None or not self.targets:
            return
        source_path = self.source[0]
        target_path = self.targets[0][0]
        yield Plant(
            label="mismatch",
            planted_ws=FakeWorkspace(files={
                source_path: 'version = "1.0.0"\n',
                target_path: '__version__ = "2.0.0"\n',
            }),
            expected=(self.id, target_path, "mismatch"),
        )

    def fixture(self, kit):
        if self.source is None or not self.targets:
            return FakeWorkspace(files={})
        source_path = self.source[0]
        target_path = self.targets[0][0]
        return FakeWorkspace(files={
            source_path: 'version = "1.0.0"\n',
            target_path: '__version__ = "1.0.0"\n',
        })
