"""Plugin-registry meta-check."""
from __future__ import annotations

from ratch import rules

import inspect

from ratch.check import Plant
from ratch.registry import MANIFEST_NAME, load_manifest_source
from ratch.result import Finding, Result, State, resolve_labels, verdict
from ratch.testing import FakeWorkspace, assert_bites

_HEADINGS = ("Rule:", "Why:", "Proven in:", "Not this:")


def _local_manifest(*, headings=_HEADINGS, min_surface=None, plants=True,
                    fixture=True, bite=True):
    doc = "\n".join(f"        {heading} sample." for heading in headings)
    lines = [
        "from ratch.check import Plant",
        "from ratch.result import Finding, Result, State",
        "from ratch.testing import FakeWorkspace",
        "class LocalCheck:",
        f'    """{doc}"""',
        "    id = 'local-check'",
        "    kind = 'gate'",
    ]
    if min_surface is not None:
        lines.append(f"    min_surface = {min_surface}")
    lines.extend([
        "    def check(self, ws):",
        "        if 'BAN' in ws.read('ok.py'):",
        "            return Result('local-check', State.FAIL, "
        "examined_n=1, findings=[Finding('local-check', 'ok.py', "
        "'BAN', message='ban')])",
        "        return Result('local-check', State.PASS, examined_n=1)",
    ])
    if plants:
        if bite:
            lines.extend([
                "    def plants(self, ws):",
                "        yield Plant('ban', FakeWorkspace("
                "files={'ok.py': 'BAN\\n'}), "
                "('local-check', 'ok.py', 'BAN'))",
            ])
        else:
            lines.extend([
                "    def plants(self, ws):",
                "        return ()",
            ])
    if fixture:
        lines.extend([
            "    def fixture(self, kit):",
            "        return FakeWorkspace(files={'ok.py': 'x = 1\\n'})",
        ])
    lines.append("CHECKS = [LocalCheck()]")
    return "\n".join(lines) + "\n"


def _headings_present(doc):
    if not doc:
        return []
    return [heading for heading in _HEADINGS if heading in doc]


def _min_surface_of(cls):
    value = getattr(cls, "min_surface", None)
    if isinstance(value, int):
        return value
    try:
        param = inspect.signature(cls.__init__).parameters.get("min_surface")
    except (TypeError, ValueError):
        return None
    if param is None or param.default is inspect.Parameter.empty:
        return None
    if isinstance(param.default, int):
        return param.default
    return None


def _instantiate(cls):
    try:
        params = inspect.signature(cls.__init__).parameters
    except (TypeError, ValueError):
        return None
    required = [
        param.name for param in params.values()
        if param.name != "self"
        and param.default is inspect.Parameter.empty
        and param.kind not in (param.VAR_POSITIONAL, param.VAR_KEYWORD)
    ]
    if required == ["package"]:
        return cls(package="_ratch_registry_probe")
    if required:
        return None
    return cls()


def _idle_constructor(inst):
    if hasattr(inst, "anchor") and getattr(inst, "anchor") is None:
        return True
    clean = inst.fixture(None)
    return (
        not list(inst.plants(clean))
        and inst.check(clean).state is State.VACUOUS
    )


def _ban_check(owner, ws):
    findings = []
    examined_n = 0
    for path in ws.tracked_files():
        examined_n += 1
        if "BAN" in ws.read(path):
            findings.append(
                Finding(owner.id, path, "BAN", message="banned token")
            )
    state = verdict(findings, examined_n, getattr(owner, "min_surface", 1))
    return Result(owner.id, state, examined_n=examined_n, findings=findings)


def _ban_plants(owner, ws):
    yield Plant(
        label="content:BAN",
        planted_ws=FakeWorkspace(files={"planted.py": "BAN\n"}),  # type: ignore[arg-type]
        expected=(owner.id, "planted.py", "BAN"),
    )


def _ban_fixture(owner, kit):
    return FakeWorkspace(files={"clean.py": "x = 1\n"})


class _CleanTooth:
    """A minimal contract-satisfying tooth for the registry fixture.

    Rule:
        Tracked files may not contain the token BAN.
    Why:
        The registry meta-check needs a clean plugin to prove PASS.
    Proven in:
        this repository's plugin-registry plants
    Not this:
        Not a project rule; a fixture double only.
    """

    id = "clean-tooth"
    kind = "gate"
    tolerates_unparseable = False
    min_surface = 1

    def check(self, ws):
        return _ban_check(self, ws)

    def plants(self, ws):
        yield from _ban_plants(self, ws)

    def fixture(self, kit):
        return _ban_fixture(self, kit)


class _MissingWhy:
    """A tooth whose docstring omits the Why heading.

    Rule:
        Tracked files may not contain the token BAN.
    Proven in:
        this repository's plugin-registry plants
    Not this:
        Not a project rule; a plant double only.
    """

    id = "missing-why"
    kind = "gate"
    tolerates_unparseable = False
    min_surface = 1

    def check(self, ws):
        return _ban_check(self, ws)

    def plants(self, ws):
        yield from _ban_plants(self, ws)

    def fixture(self, kit):
        return _ban_fixture(self, kit)


class _NoMinSurface:
    """A tooth that never declares min_surface.

    Rule:
        Tracked files may not contain the token BAN.
    Why:
        The registry meta-check must refuse a plugin with no floor.
    Proven in:
        this repository's plugin-registry plants
    Not this:
        Not a project rule; a plant double only.
    """

    id = "no-min-surface"
    kind = "gate"
    tolerates_unparseable = False

    def check(self, ws):
        return _ban_check(self, ws)

    def plants(self, ws):
        yield from _ban_plants(self, ws)

    def fixture(self, kit):
        return _ban_fixture(self, kit)


class _Toothless:
    """A tooth that exposes no plants.

    Rule:
        Tracked files may not contain the token BAN.
    Why:
        The registry meta-check must refuse a plugin that cannot bite.
    Proven in:
        this repository's plugin-registry plants
    Not this:
        Not a project rule; a plant double only.
    """

    id = "toothless"
    kind = "gate"
    tolerates_unparseable = False
    min_surface = 1

    def check(self, ws):
        return Result(self.id, State.PASS, examined_n=1)

    def fixture(self, kit):
        return FakeWorkspace(files={"clean.py": "x = 1\n"})


class _NoFixture:
    """A tooth that exposes no fixture method.

    Rule:
        Tracked files may not contain the token BAN.
    Why:
        The registry meta-check must refuse a plugin with no fixture.
    Proven in:
        this repository's plugin-registry plants
    Not this:
        Not a project rule; a plant double only.
    """

    id = "no-fixture"
    kind = "gate"
    tolerates_unparseable = False
    min_surface = 1

    def check(self, ws):
        return _ban_check(self, ws)

    def plants(self, ws):
        yield from _ban_plants(self, ws)


class _BrokenBite:
    """A tooth that never FAILs its plants.

    Rule:
        Tracked files may not contain the token BAN.
    Why:
        The registry meta-check must refuse a plugin whose plants do not bite.
    Proven in:
        this repository's plugin-registry plants
    Not this:
        Not a project rule; a plant double only.
    """

    id = "broken-bite"
    kind = "gate"
    tolerates_unparseable = False
    min_surface = 1

    def check(self, ws):
        return Result(self.id, State.PASS, examined_n=1)

    def plants(self, ws):
        yield from _ban_plants(self, ws)

    def fixture(self, kit):
        return _ban_fixture(self, kit)


class PluginRegistry:
    """Refuse a registered plugin that does not carry the check contract.

    Rule:
        Every plugin in the workspace catalog must carry a four-heading
        docstring, a min_surface of at least 1, and plants and fixture
        methods. Gate plugins must also pass assert_bites; eyes do not.
        configured=True (default; configured=False opts out) additionally
        proves configured manifest instances of shipped classes via
        assert_bites, skipping the PluginRegistry instance itself; a class or instance declaring
        self_test = "sample" (with self_test_reason, e.g. via
        sample_limited(check, reason)) is reported as a diagnostic note on
        the PASS result instead of a finding.

    Why:
        A registered plugin with no plants, no floor, or no headings is a
        dark gate: it looks enabled while proving nothing. The registry
        meta-check makes the authoring contract a blocking tooth.

    Proven in:
        A registry meta-check: four-heading docstring, min_surface,
        plants, fixture, and assert_bites on gate plugins.

    Not this:
        Not a judgment of Why: prose quality. Not the manifest-purity
        check (side-effect-free import, identical repr). Not the rule
        that only listed plugins RUN — discovery makes plugins available;
        the manifest still chooses what executes.
    """

    id = "plugin-registry"
    kind = "meta"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, configured=True):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self.configured = configured

    def _inspect_contract(self, name, cls, inst, floor, *,
                          idle_escape, check_self_test, notes=None,
                          proofs=None):
        findings = []
        target = inst if inst is not None else cls
        if _headings_present(cls.__doc__) != list(_HEADINGS):
            findings.append(Finding(
                self.id, name, "four-heading docstring",
                message=f"{name}: four-heading docstring"))
        if (
            not isinstance(floor, int)
            or isinstance(floor, bool)
            or floor < 1
        ):
            findings.append(Finding(
                self.id, name, "min_surface",
                message=f"{name}: min_surface"))
        if not callable(getattr(target, "plants", None)):
            findings.append(Finding(
                self.id, name, "plants", message=f"{name}: plants"))
        if not callable(getattr(target, "fixture", None)):
            findings.append(Finding(
                self.id, name, "fixture", message=f"{name}: fixture"))
        if findings:
            return findings
        if inst is None:
            try:
                inst = _instantiate(cls)
            except Exception:
                findings.append(Finding(
                    self.id, name, "construct",
                    message=f"{name}: construct"))
                return findings
            if inst is None:
                findings.append(Finding(
                    self.id, name, "construct",
                    message=f"{name}: unconstructable"))
                return findings

        def note_sample():
            reason = " ".join(str(getattr(
                inst, "self_test_reason",
                getattr(cls, "self_test_reason", "sample-only plants"),
            )).split())
            note = f"{name}: self_test sample: {reason}"
            if notes is not None and note not in notes:
                notes.append(note)
            if proofs is not None:
                proofs[name] = {"self_test": "sample", "reason": reason}

        if check_self_test:
            self_test = getattr(
                inst, "self_test", getattr(cls, "self_test", "config"))
            if self_test == "sample":
                note_sample()
                return findings
        kind = getattr(inst, "kind", getattr(cls, "kind", "gate"))
        if kind != "eye":
            try:
                assert_bites(inst, None)
            except Exception as exc:
                if idle_escape and _idle_constructor(inst):
                    return findings
                if check_self_test:
                    self_test = getattr(
                        inst, "self_test",
                        getattr(cls, "self_test", "config"))
                    if self_test == "sample":
                        note_sample()
                        return findings
                if idle_escape:
                    findings.append(Finding(
                        self.id, name, "assert_bites",
                        message=f"{name}: assert_bites"))
                else:
                    findings.append(Finding(
                        self.id, name, "assert_bites",
                        message=f"{name}: assert_bites: {exc}"))
            else:
                if proofs is not None:
                    proofs.setdefault(name, {"self_test": "config"})
        return findings

    def _inspect(self, name, cls):
        return self._inspect_contract(
            name, cls, None, _min_surface_of(cls),
            idle_escape=True, check_self_test=False)

    def _inspect_local(self, name, inst, notes=None, proofs=None):
        return self._inspect_contract(
            name, type(inst), inst, getattr(inst, "min_surface", 1),
            idle_escape=False, check_self_test=self.configured, notes=notes,
            proofs=proofs)

    def _manifest_entries(self, ws):
        tracked = set(ws.tracked_files())
        if MANIFEST_NAME not in tracked:
            return [], []
        try:
            source = ws.read(MANIFEST_NAME)
            module = load_manifest_source(
                source, "ratch_plugin_registry_manifest",
                repo_root=getattr(ws, "repo_root", None),
            )
        except Exception as exc:
            return [], [Finding(
                "plugin-registry", MANIFEST_NAME, "manifest",
                message=f"manifest load failed: {exc}",
            )]
        checks = list(getattr(module, "CHECKS", ()))
        try:
            labels = resolve_labels(checks)
        except ValueError as exc:
            return [], [Finding(
                "plugin-registry", MANIFEST_NAME, "labels",
                message=f"manifest labels: {exc}",
            )]
        entries = []
        for label, inst in zip(labels, checks):
            if isinstance(inst, PluginRegistry):
                continue
            cls = type(inst)
            if cls.__module__.startswith("ratch.checks") and not self.configured:
                continue
            entries.append((label, inst))
        return entries, []

    def config(self):
        return {
            "configured": rules.at_least(
                self.configured, order=(False, True),
            ),
        }

    def check(self, ws):
        catalog = ws.plugin_classes()
        findings = []
        examined_n = 0
        for name in sorted(catalog):
            examined_n += 1
            findings.extend(self._inspect(name, catalog[name]))
        entries, manifest_findings = self._manifest_entries(ws)
        findings.extend(manifest_findings)
        notes = []
        proofs = {}
        for name, inst in entries:
            examined_n += 1
            findings.extend(self._inspect_local(name, inst, notes, proofs))
        return Result(
            self.id, verdict(findings, examined_n, self.min_surface),
            examined_n=examined_n, skipped_n=ws.skipped_n,
            unparseable_n=0, findings=findings,
            diagnostic="; ".join(notes), proofs=proofs,
        )

    def plants(self, ws):
        yield from self._catalog_plants()
        for label, manifest, anchor in (
            (
                "local:heading",
                _local_manifest(
                    headings=("Rule:", "Proven in:", "Not this:"),
                ),
                "four-heading docstring",
            ),
            ("local:min_surface", _local_manifest(min_surface=0),
             "min_surface"),
            ("local:plants", _local_manifest(plants=False), "plants"),
            ("local:fixture", _local_manifest(fixture=False), "fixture"),
            ("local:assert_bites", _local_manifest(bite=False),
             "assert_bites"),
        ):
            yield Plant(
                label=label,
                planted_ws=FakeWorkspace(files={
                    "ok.py": "x = 1\n",
                    MANIFEST_NAME: manifest,
                }),
                expected=(self.id, "local-check", anchor),
            )

    def _catalog_plants(self):
        missing_why = FakeWorkspace(
            files={"ok.py": "x = 1\n"},
            plugin_classes={"missing-why": _MissingWhy},
        )
        yield Plant(
            label="heading:Why:",
            planted_ws=missing_why,  # type: ignore[arg-type]
            expected=(self.id, "missing-why", "four-heading docstring"),
        )
        no_floor = FakeWorkspace(
            files={"ok.py": "x = 1\n"},
            plugin_classes={"no-min-surface": _NoMinSurface},
        )
        yield Plant(
            label="min_surface",
            planted_ws=no_floor,  # type: ignore[arg-type]
            expected=(self.id, "no-min-surface", "min_surface"),
        )
        toothless = FakeWorkspace(
            files={"ok.py": "x = 1\n"},
            plugin_classes={"toothless": _Toothless},
        )
        yield Plant(
            label="plants",
            planted_ws=toothless,  # type: ignore[arg-type]
            expected=(self.id, "toothless", "plants"),
        )
        no_fixture = FakeWorkspace(
            files={"ok.py": "x = 1\n"},
            plugin_classes={"no-fixture": _NoFixture},
        )
        yield Plant(
            label="fixture",
            planted_ws=no_fixture,  # type: ignore[arg-type]
            expected=(self.id, "no-fixture", "fixture"),
        )
        broken_bite = FakeWorkspace(
            files={"ok.py": "x = 1\n"},
            plugin_classes={"broken-bite": _BrokenBite},
        )
        yield Plant(
            label="assert_bites",
            planted_ws=broken_bite,  # type: ignore[arg-type]
            expected=(self.id, "broken-bite", "assert_bites"),
        )

    def fixture(self, kit):
        return FakeWorkspace(
            files={"ok.py": "x = 1\n", MANIFEST_NAME: _local_manifest()},
            plugin_classes={"clean-tooth": _CleanTooth},
        )
