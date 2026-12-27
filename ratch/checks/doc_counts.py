"""doc-counts-match-ssot check."""
from ratch import rules
import re

from ratch.check import Plant
from ratch.checks import compile_pin
from ratch.registry import discover
from ratch.result import Finding, Result, State, verdict
from ratch.testing import FakeWorkspace


def render_checks_region():
    return f"catalog_n={len(discover())}\n"


class Pin:
    def __init__(self, path, pattern, ssot_key):
        self.path, self.pattern = compile_pin(path, pattern)
        self.ssot_key = ssot_key


_DEFAULT_PINS = (
    Pin("README.md", r"^catalog_n=(\d+)$", "discover_n"),
)


class DocCountsMatchSSot:
    """Pin a README capture to a runtime catalog count.

    Rule:
        README.md must contain a catalog_n=N line whose N equals
        len(discover()).

    Why:
        A hand-typed catalog size in prose rots the moment a plugin is
        added; the entry-point catalog is the SSOT.

    Proven in:
        This repository: README catalog_n equals the live entry-point
        catalog size from discover().

    Not this:
        Not a full README renderer. Not an enabled-set count (that
        needs a Workspace-aware manifest reader). Not a match scoped
        only to the generated HTML region.
    """

    id = "doc-counts-match-ssot"
    kind = "meta"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, pins=None):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self.pins = _DEFAULT_PINS if pins is None else pins

    def _ssot(self, key):
        if key == "discover_n":
            return str(len(discover()))
        raise ValueError(f"unknown ssot_key {key}")

    def config(self):
        return {"pins": rules.superset(self.pins)}

    def check(self, ws):
        tracked = set(ws.tracked_files())
        findings = []
        texts = {}
        for pin in self.pins:
            if pin.path not in tracked:
                continue
            if pin.path not in texts:
                texts[pin.path] = ws.read(pin.path)
            matched = False
            for lineno, line in enumerate(
                texts[pin.path].splitlines(), start=1,
            ):
                hit = pin.pattern.search(line)
                if hit is None:
                    continue
                matched = True
                if hit.group(1) != self._ssot(pin.ssot_key):
                    findings.append(
                        Finding(self.id, pin.path, "catalog_n",
                                line=lineno,
                                message="catalog_n disagrees with discover()")
                    )
            if not matched:
                findings.append(
                    Finding(self.id, pin.path, "catalog_n",
                            message="catalog_n line missing")
                )
        return Result(
            self.id, verdict(findings, len(texts), self.min_surface),
            examined_n=len(texts), skipped_n=ws.skipped_n, findings=findings,
        )

    def _pin_line(self, pin, value):
        if pin.ssot_key != "discover_n":
            raise ValueError(f"unsupported ssot_key {pin.ssot_key}")
        source = pin.pattern.pattern
        candidates = []
        if source.startswith("^"):
            source_parts = source[1:]
        else:
            source_parts = source
        if source_parts.endswith("$"):
            source_parts = source_parts[:-1]
        groups = list(re.finditer(r"\((?:\\.|[^()])+\)", source_parts))
        if groups:
            first = groups[0]
            candidate = (
                source_parts[:first.start()] + value
                + source_parts[first.end():]
            )
            candidates.append(candidate)
        if value.isdigit():
            candidates.extend([
                f"catalog_n={value}", f"count={value}", f"N={value}",
                value,
            ])
        for candidate in candidates:
            hit = pin.pattern.search(candidate)
            if hit is not None and hit.lastindex and hit.group(1) == value:
                return candidate
        raise ValueError(
            f"cannot synthesize a line matching pin {source!r} "
            f"with group(1) == {value!r}"
        )

    def _self_test_files(self, wrong):
        if not self.pins:
            raise ValueError("doc-counts pins must not be empty")
        files = {}
        for pin in self.pins:
            value = self._ssot(pin.ssot_key)
            if wrong:
                try:
                    value = str(int(value) + 1)
                except ValueError:
                    value = value + "x"
            line = self._pin_line(pin, value)
            files.setdefault(pin.path, []).append(line)
        result = {}
        for path, lines in files.items():
            result[path] = "\n".join(lines) + "\n"
        return result

    def plants(self, ws):
        files = self._self_test_files(wrong=True)
        first_path = next(iter(files))
        yield Plant(
            label="wrong-catalog-n",
            planted_ws=FakeWorkspace(files=files),
            expected=(self.id, first_path, "catalog_n"),
        )

    def fixture(self, kit):
        return FakeWorkspace(files=self._self_test_files(wrong=False))
