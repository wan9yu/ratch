"""Exemption-liveness meta-check."""
from ratch import rules
import datetime
from collections.abc import Iterable

from ratch.check import Plant
from ratch.checks import match_globs
from ratch.exemptions import DATE_RX, NON_PATH_KINDS, check_records
from ratch.registry import MANIFEST_NAME, load_manifest_source
from ratch.result import (
    Finding, MeasuredValue, MState, Result, State, resolve_labels,
    verdict,
)
from ratch.testing import FakeWorkspace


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


def _scope_records(owner, check):
    hook = getattr(check, "scopes", None)
    if hook is None:
        return []
    if not callable(hook):
        raise ValueError(f"{owner}: scopes must be callable")
    raw = hook()
    if isinstance(raw, (str, bytes)) or not isinstance(raw, Iterable):
        raise ValueError(
            f"{owner}: scopes() must return (kind, value) pairs"
        )
    entries = []
    for entry in raw:
        try:
            kind, value = entry
        except (TypeError, ValueError):
            raise ValueError(
                f"{owner}: malformed scope entry: {entry!r}"
            ) from None
        if kind not in ("paths", "files"):
            raise ValueError(
                f"{owner}: malformed scope entry: {entry!r}"
            )
        if not isinstance(value, str) or not value:
            raise ValueError(
                f"{owner}: malformed scope entry: {entry!r}"
            )
        entries.append((kind, value))
    return entries


class ExemptionLiveness:
    """Require every configured path-glob exclusion to match a tracked path.

    Rule:
        Load the repo-root ratch_checks.py manifest and inspect every
        check's optional exemptions() hook. Each path-kind entry
        (exclude_paths, allow_paths, attr_allow_paths) must match at
        least one tracked path via match_globs; allow_regex,
        identity_allow_regex, skip_allow_importorskip,
        skip_allow_skipif_reason and budget entries are skipped and not
        counted. A glob matching zero tracked paths is FAIL with path =
        owner label (stable label or id#n for duplicates in the manifest)
        and anchor kind:value. Entries carrying an until() expiry have
        their exact YYYY-MM-DD date checked against ws.now(): expired is
        FAIL (anchor kind:value:expired:date), malformed is ERROR, today
        is not expired; measured reports the nearest expiry date.
        examined_n counts path entries verified; zero entries is
        NOT_APPLICABLE (exit 0).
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
        covers those). With check_scopes=True, configured paths=/files=
        selectors are validated via optional scopes() hooks (paths match
        globs; files match exact tracked paths); check_scopes=False opts
        out. Not a would-be-finding proof for excluded files.
    """

    id = "exemption-liveness"
    kind = "meta"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, check_scopes=True):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self.check_scopes = check_scopes

    def config(self):
        return {
            "check_scopes": rules.at_least(
                self.check_scopes, order=(False, True),
            ),
        }

    def check(self, ws):
        tracked = list(ws.tracked_files())
        if MANIFEST_NAME not in tracked:
            return Result(
                self.id, verdict([], 0, self.min_surface),
                examined_n=0, skipped_n=ws.skipped_n, findings=[],
                diagnostic="ratch_checks.py is absent; no exemptions",
            )
        source = ws.read(MANIFEST_NAME)
        try:
            module = load_manifest_source(
                source, "ratch_exemption_liveness",
                repo_root=getattr(ws, "repo_root", None),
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
        try:
            owners = resolve_labels(checks)
        except ValueError as exc:
            return Result(
                self.id, State.ERROR, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
                diagnostic=str(exc),
            )
        findings = []
        examined_n = 0
        expiry_dates = []
        today = ws.now()
        for check, owner in zip(checks, owners):
            try:
                records = check_records(owner, check)
            except ValueError as exc:
                return Result(
                    self.id, State.ERROR, examined_n=0,
                    skipped_n=ws.skipped_n, findings=[],
                    diagnostic=str(exc),
                )
            for record in records:
                if record.expires is not None:
                    try:
                        if not DATE_RX.fullmatch(record.expires):
                            raise ValueError(record.expires)
                        expires_date = datetime.date.fromisoformat(
                            record.expires
                        )
                    except ValueError:
                        return Result(
                            self.id, State.ERROR, examined_n=0,
                            skipped_n=ws.skipped_n, findings=[],
                            diagnostic=(
                                f"{owner}: malformed expiry: "
                                f"{record.expires!r}"
                            ),
                        )
                    expiry_dates.append(expires_date)
                    if expires_date < today:
                        findings.append(
                            Finding(
                                self.id, owner,
                                f"{record.kind}:{record.value}:expired:"
                                f"{record.expires}",
                                message=(
                                    f"expired exemption: {record.kind}="
                                    f"{record.value} (expired "
                                    f"{record.expires})"
                                ),
                            )
                        )
                if record.kind in NON_PATH_KINDS:
                    continue
                examined_n += 1
                if any(
                    match_globs(path, (record.value,)) for path in tracked
                ):
                    continue
                findings.append(
                    Finding(
                        self.id, owner,
                        f"{record.kind}:{record.value}",
                        message=(
                            f"stale exemption: {record.kind}="
                            f"{record.value}"
                        ),
                    )
                )
            if self.check_scopes:
                try:
                    scope_entries = _scope_records(owner, check)
                except ValueError as exc:
                    return Result(
                        self.id, State.ERROR, examined_n=0,
                        skipped_n=ws.skipped_n, findings=[],
                        diagnostic=str(exc),
                    )
                for kind, value in scope_entries:
                    examined_n += 1
                    if kind == "paths":
                        matched = any(
                            match_globs(path, (value,)) for path in tracked
                        )
                    else:
                        matched = value in tracked
                    if not matched:
                        findings.append(
                            Finding(
                                self.id, owner,
                                f"scope:{kind}:{value}",
                                message=f"stale scope: {kind}={value}",
                            )
                        )
        measured = None
        if expiry_dates:
            nearest = min(expiry_dates)
            measured = MeasuredValue(
                value=f"nearest expiry {nearest.isoformat()}",
                state=MState.MEASURED,
                source="exemption_expiry",
                measured_at=today,
            )
        if findings:
            return Result(
                self.id, State.FAIL, examined_n=examined_n,
                skipped_n=ws.skipped_n, findings=findings,
                measured=measured,
            )
        if examined_n == 0:
            return Result(
                self.id, State.NOT_APPLICABLE, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
                measured=measured,
                diagnostic="no exemption globs configured",
            )
        return Result(
            self.id, verdict([], examined_n, self.min_surface),
            examined_n=examined_n, skipped_n=ws.skipped_n, findings=[],
            measured=measured,
        )

    def plants(self, ws):
        expired_manifest = (
            "from ratch.exemptions import until\n"
            "class HookCheck:\n"
            "    id = 'hook-check'\n"
            "    def exemptions(self):\n"
            "        return [('exclude_paths', "
            "until('docs/**', '2000-01-01'))]\n"
            "CHECKS = [HookCheck()]\n"
        )
        yield Plant(
            label="expired-exclude",
            planted_ws=FakeWorkspace(files={
                "ratch_checks.py": expired_manifest,
                "docs/a.md": "x\n",
            }),
            expected=(
                self.id, "hook-check",
                "exclude_paths:docs/**:expired:2000-01-01",
            ),
        )
        yield Plant(
            label="stale-exclude",
            planted_ws=FakeWorkspace(files={
                MANIFEST_NAME: _manifest_exclude("missing/**"),
                "README.md": "The ratchet turns one way.\n",
            }),
            expected=(
                self.id, "no-first-person", "exclude_paths:missing/**",
            ),
        )
        yield Plant(
            label="stale-allow",
            planted_ws=FakeWorkspace(files={
                MANIFEST_NAME: _manifest_allow_paths("missing/**"),
                "app.py": "x = 1\n",
            }),
            expected=(
                self.id, "confined-import", "allow_paths:missing/**",
            ),
        )
        if self.check_scopes:
            yield Plant(
                label="stale-scope",
                planted_ws=FakeWorkspace(files={
                    MANIFEST_NAME: (
                        "from ratch.checks.skipped_tests import "
                        "NoSkippedTests\n"
                        "CHECKS = [NoSkippedTests(paths=('missing/**',))]\n"
                    ),
                    "README.md": "The ratchet turns one way.\n",
                }),
                expected=(
                    self.id, "no-skipped-tests", "scope:paths:missing/**",
                ),
            )

    def fixture(self, kit):
        if self.check_scopes:
            return FakeWorkspace(files={
                MANIFEST_NAME: (
                    "from ratch.checks.skipped_tests import NoSkippedTests\n"
                    "CHECKS = [NoSkippedTests(paths=('tests/*.py',))]\n"
                ),
                "tests/test_a.py": "x = 1\n",
            })
        return FakeWorkspace(files={
            MANIFEST_NAME: _manifest_exclude("docs/**"),
            "README.md": "The ratchet turns one way.\n",
            "docs/a.md": "The ratchet turns one way.\n",
        })
