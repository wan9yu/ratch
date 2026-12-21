"""Exemption-liveness meta-check."""
from collections.abc import Iterable

from ratch.check import Plant
from ratch.checks import match_globs
from ratch.registry import load_manifest_source
from ratch.result import Finding, Result, State, instance_labels
from ratch.testing import FakeWorkspace

_MANIFEST = "ratch_checks.py"


def _manifest_exclude(glob):
    return (
        "from ratch.checks.first_person import NoFirstPerson\n"
        f"CHECKS = [NoFirstPerson(exclude_paths=({glob!r},))]\n"
    )


def _manifest_allow_paths(glob):
    return (
        "from ratch.checks.confined_import import ConfinedImport\n"
        "CHECKS = [ConfinedImport(names=('os',), "
        f"allow_paths=({glob!r},))]\n"
    )


class ExemptionLiveness:
    """Require every configured path-glob exclusion to match a tracked path.

    Rule:
        Load the repo-root ratch_checks.py manifest and inspect every
        check's optional exemptions() hook. Each (kind, glob) entry
        (exclude_paths, allow_paths, attr_allow_paths) must match at
        least one tracked path via match_globs; a glob matching zero
        tracked paths is FAIL with path = owner id (id#n for duplicate
        ids in the manifest) and anchor kind:glob. examined_n counts
        entries verified; zero entries is NOT_APPLICABLE (exit 0).
        A missing manifest is VACUOUS; an unloadable or unparseable
        manifest, or one missing CHECKS, is ERROR. Liveness is path-level
        existence only (no would-be-finding tracking); inclusion scopes
        such as paths= and files= are not exemptions.

    Why:
        Dead exemptions accumulate silently and keep allowing shapes that
        no longer exist; a machine can prove every configured exclusion
        still names a real tracked path.

    Proven in:
        This repository's manifest checks with exclusions; plants with a
        stale exclude_paths and allow_paths plus a clean fixture with a
        live glob.

    Not this:
        Not a check of regex allow= entries (NoAiSignatures fail_stale
        covers those). Not a scan of paths= or files= selectors. Not a
        would-be-finding proof for excluded files.
    """

    id = "exemption-liveness"
    kind = "meta"
    tolerates_unparseable = False

    def __init__(self, min_surface=1):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface

    def _state(self, findings, examined_n):
        if findings:
            return State.FAIL
        if examined_n < self.min_surface:
            return State.VACUOUS
        return State.PASS

    def check(self, ws):
        tracked = list(ws.tracked_files())
        if _MANIFEST not in tracked:
            return Result(
                self.id, self._state([], 0),
                examined_n=0, skipped_n=ws.skipped_n, findings=[],
                diagnostic="ratch_checks.py is absent; no exemptions",
            )
        source = ws.read(_MANIFEST)
        try:
            module = load_manifest_source(
                source, "ratch_exemption_liveness",
            )
        except Exception as exc:
            return Result(
                self.id, State.ERROR, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
                diagnostic=f"{type(exc).__name__}: {exc}",
            )
        checks = getattr(module, "CHECKS", None)
        if checks is None:
            return Result(
                self.id, State.ERROR, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
                diagnostic="manifest missing CHECKS",
            )
        checks = list(checks)
        ids = [getattr(check, "id", repr(check)) for check in checks]
        owners = instance_labels(ids)
        findings = []
        examined_n = 0
        for check, check_id, owner in zip(checks, ids, owners):
            hook = getattr(check, "exemptions", None)
            if not callable(hook):
                continue
            entries = hook()
            if (
                isinstance(entries, (str, bytes))
                or not isinstance(entries, Iterable)
            ):
                return Result(
                    self.id, State.ERROR, examined_n=0,
                    skipped_n=ws.skipped_n, findings=[],
                    diagnostic=(
                        f"{owner}: exemptions() must return "
                        "(kind, glob) pairs"
                    ),
                )
            for entry in entries:
                if isinstance(entry, (str, bytes)):
                    return Result(
                        self.id, State.ERROR, examined_n=0,
                        skipped_n=ws.skipped_n, findings=[],
                        diagnostic=(
                            f"{owner}: malformed exemption entry: {entry!r}"
                        ),
                    )
                try:
                    kind, glob, *_ = entry
                except (TypeError, ValueError):
                    return Result(
                        self.id, State.ERROR, examined_n=0,
                        skipped_n=ws.skipped_n, findings=[],
                        diagnostic=(
                            f"{owner}: malformed exemption entry: {entry!r}"
                        ),
                    )
                if not isinstance(kind, str) or not isinstance(glob, str):
                    return Result(
                        self.id, State.ERROR, examined_n=0,
                        skipped_n=ws.skipped_n, findings=[],
                        diagnostic=(
                            f"{owner}: malformed exemption entry: {entry!r}"
                        ),
                    )
                examined_n += 1
                if any(
                    match_globs(path, (glob,)) for path in tracked
                ):
                    continue
                findings.append(
                    Finding(
                        self.id, owner, f"{kind}:{glob}",
                        message=f"stale exemption: {kind}={glob}",
                    )
                )
        if findings:
            return Result(
                self.id, State.FAIL, examined_n=examined_n,
                skipped_n=ws.skipped_n, findings=findings,
            )
        if examined_n == 0:
            return Result(
                self.id, State.NOT_APPLICABLE, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
                diagnostic="no exemption globs configured",
            )
        return Result(
            self.id, self._state([], examined_n),
            examined_n=examined_n, skipped_n=ws.skipped_n, findings=[],
        )

    def plants(self, ws):
        yield Plant(
            label="stale-exclude",
            planted_ws=FakeWorkspace(files={
                _MANIFEST: _manifest_exclude("missing/**"),
                "README.md": "The ratchet turns one way.\n",
            }),
            expected=(
                self.id, "no-first-person", "exclude_paths:missing/**",
            ),
        )
        yield Plant(
            label="stale-allow",
            planted_ws=FakeWorkspace(files={
                _MANIFEST: _manifest_allow_paths("missing/**"),
                "app.py": "x = 1\n",
            }),
            expected=(
                self.id, "confined-import", "allow_paths:missing/**",
            ),
        )

    def fixture(self, kit):
        return FakeWorkspace(files={
            _MANIFEST: _manifest_exclude("docs/**"),
            "README.md": "The ratchet turns one way.\n",
            "docs/a.md": "The ratchet turns one way.\n",
        })
