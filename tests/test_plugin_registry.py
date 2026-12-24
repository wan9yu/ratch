from ratch.checks.ai_signatures import NoAiSignatures
from ratch.checks.circular_import import NoCircularImport
from ratch.checks.first_person import NoFirstPerson
from ratch.checks.forbidden_literal import NoForbiddenLiteral
from ratch.checks.plugin_registry import PluginRegistry, _CleanTooth, _local_manifest
from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites


def _ws(plugin_classes):
    return FakeWorkspace(files={"ok.py": "x = 1\n"}, plugin_classes=plugin_classes)


def plugin_registry_should_fail_when_a_plugin_docstring_omits_a_required_heading():
    from ratch.checks.plugin_registry import _MissingWhy

    result = PluginRegistry().check(_ws({"missing-why": _MissingWhy}))

    assert result.state is State.FAIL
    assert any(
        finding.identity == ("plugin-registry", "missing-why", "four-heading docstring")
        for finding in result.findings
    )


def plugin_registry_should_fail_when_a_plugin_declares_no_min_surface():
    from ratch.checks.plugin_registry import _NoMinSurface

    result = PluginRegistry().check(_ws({"no-min-surface": _NoMinSurface}))

    assert result.state is State.FAIL
    assert any(
        finding.identity == ("plugin-registry", "no-min-surface", "min_surface")
        for finding in result.findings
    )


def plugin_registry_should_fail_when_a_plugin_exposes_no_plants():
    from ratch.checks.plugin_registry import _Toothless

    result = PluginRegistry().check(_ws({"toothless": _Toothless}))

    assert result.state is State.FAIL
    assert any(
        finding.identity == ("plugin-registry", "toothless", "plants")
        for finding in result.findings
    )


def plugin_registry_should_fail_when_a_plugin_exposes_no_fixture():
    from ratch.checks.plugin_registry import _NoFixture

    result = PluginRegistry().check(_ws({"no-fixture": _NoFixture}))

    assert result.state is State.FAIL
    assert any(
        finding.identity == ("plugin-registry", "no-fixture", "fixture")
        for finding in result.findings
    )


def plugin_registry_should_fail_when_a_plugin_does_not_bite_its_plants():
    from ratch.checks.plugin_registry import _BrokenBite

    result = PluginRegistry().check(_ws({"broken-bite": _BrokenBite}))

    assert result.state is State.FAIL
    assert any(
        finding.identity == ("plugin-registry", "broken-bite", "assert_bites")
        for finding in result.findings
    )


def plugin_registry_should_pass_when_a_plugin_carries_the_full_contract():
    ws = _ws({"clean-tooth": _CleanTooth})

    result = PluginRegistry().check(ws)

    assert result.state is State.PASS
    assert result.findings == []


def plugin_registry_should_be_vacuous_when_no_plugin_is_registered():
    result = PluginRegistry().check(_ws({}))

    assert result.state is State.VACUOUS

    assert result.examined_n == 0


def plugin_registry_should_pass_when_the_shipped_teeth_are_the_catalog():
    result = PluginRegistry().check(_ws({
        "no-forbidden-literal": NoForbiddenLiteral,
        "no-first-person": NoFirstPerson,
        "no-ai-signatures": NoAiSignatures,
        "no-circular-import": NoCircularImport,
    }))

    assert result.state is State.PASS

    assert result.findings == []


def plugin_registry_should_bite_its_plants_when_checked_against_its_own_fixture(tmp_path):
    check = PluginRegistry()

    assert_bites(check, tmp_path)

    assert check.id


def plugin_registry_should_be_discoverable_when_registered_as_an_entry_point():
    from ratch.registry import discover

    actual_plugin = discover().get('plugin-registry')

    expected_plugin = PluginRegistry
    assert actual_plugin is expected_plugin


def _local_ws(manifest):
    return FakeWorkspace(files={
        "ok.py": "x = 1\n",
        "ratch_checks.py": manifest,
    })


def plugin_registry_should_fail_when_a_manifest_local_check_omits_a_heading():
    ws = _local_ws(_local_manifest(
        headings=("Rule:", "Proven in:", "Not this:"),
    ))

    result = PluginRegistry().check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == (
            "plugin-registry", "local-check", "four-heading docstring",
        )
        for f in result.findings
    )


def plugin_registry_should_fail_when_a_manifest_local_check_declares_no_floor():
    ws = _local_ws(_local_manifest(min_surface=0))

    result = PluginRegistry().check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("plugin-registry", "local-check", "min_surface")
        for f in result.findings
    )


def plugin_registry_should_fail_when_a_manifest_local_check_exposes_no_plants():
    ws = _local_ws(_local_manifest(plants=False))

    result = PluginRegistry().check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("plugin-registry", "local-check", "plants")
        for f in result.findings
    )


def plugin_registry_should_fail_when_a_manifest_local_check_exposes_no_fixture():
    ws = _local_ws(_local_manifest(fixture=False))

    result = PluginRegistry().check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("plugin-registry", "local-check", "fixture")
        for f in result.findings
    )


def plugin_registry_should_fail_when_a_manifest_local_check_does_not_bite():
    ws = _local_ws(_local_manifest(bite=False))

    result = PluginRegistry().check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("plugin-registry", "local-check", "assert_bites")
        for f in result.findings
    )


def plugin_registry_should_pass_when_a_manifest_local_check_carries_the_contract():
    ws = _local_ws(_local_manifest())

    result = PluginRegistry().check(ws)

    assert result.state is State.PASS
    assert result.findings == []
    assert result.examined_n == 1


def plugin_registry_should_skip_configured_catalog_instances_when_the_manifest_uses_them():
    manifest = (
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "CHECKS = [ExemptionGrowth(anchor='v0.2.1')]\n"
    )
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n", "ratch_checks.py": manifest},
        plugin_classes={"clean-tooth": _CleanTooth},
    )

    result = PluginRegistry().check(ws)

    assert result.state is State.PASS
    assert result.findings == []


def plugin_registry_should_exempt_eye_local_checks_when_assert_bites_runs():
    manifest = (
        "class LocalEye:\n"
        "    \"\"\"Rule:\n"
        "    Why:\n"
        "    Proven in:\n"
        "    Not this:\n"
        "    \"\"\"\n"
        "    id = 'local-eye'\n"
        "    kind = 'eye'\n"
        "    def check(self, ws):\n"
        "        return None\n"
        "    def plants(self, ws):\n"
        "        return ()\n"
        "    def fixture(self, kit):\n"
        "        return None\n"
        "CHECKS = [LocalEye()]\n"
    )
    ws = _local_ws(manifest)

    result = PluginRegistry().check(ws)

    assert result.state is State.PASS


def plugin_registry_should_fail_when_a_manifest_cannot_be_loaded():
    ws = _local_ws("this is not valid python !!!\n")

    result = PluginRegistry().check(ws)

    assert result.state is State.FAIL
    assert any(
        f.anchor == "manifest" for f in result.findings
    )


def plugin_registry_should_pass_when_configured_mode_proves_a_shipped_instance():
    manifest = (
        "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
        "CHECKS = [NoForbiddenLiteral(patterns=('ban[n]ed',))]\n"
    )
    ws = FakeWorkspace(files={"ok.py": "x = 1\n", "ratch_checks.py": manifest})

    result = PluginRegistry(configured=True).check(ws)

    assert result.state is State.PASS
    assert result.findings == []
    assert result.examined_n == 1


def plugin_registry_should_report_self_test_when_a_configured_class_is_sample_limited():
    manifest = (
        "from ratch.checks.value_parity import ValueParity\n"
        "CHECKS = [ValueParity(source=('a.py', r'^v = \"([^\"]+)\"'), "
        "targets=(('b.py', r'^v = \"([^\"]+)\"'),))]\n"
    )
    ws = FakeWorkspace(files={
        "a.py": 'v = "1"\n',
        "b.py": 'v = "1"\n',
        "ratch_checks.py": manifest,
    })

    result = PluginRegistry(configured=True).check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("plugin-registry", "value-parity", "self_test")
        for f in result.findings
    )
    assert any("sample" in f.message for f in result.findings)


def plugin_registry_should_fail_when_a_configured_instance_cannot_prove_bites():
    manifest = (
        "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
        "CHECKS = [NoForbiddenLiteral(patterns=('ban[n]ed',), "
        "exclude_paths=('**',))]\n"
    )
    ws = FakeWorkspace(files={"ok.py": "x = 1\n", "ratch_checks.py": manifest})

    result = PluginRegistry(configured=True).check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("plugin-registry", "no-forbidden-literal",
                       "assert_bites")
        and "sample" in f.message
        for f in result.findings
    )


def plugin_registry_should_skip_itself_when_configured_mode_loads_the_manifest():
    manifest = (
        "from ratch.checks.plugin_registry import PluginRegistry\n"
        "CHECKS = [PluginRegistry(configured=True)]\n"
    )
    ws = FakeWorkspace(files={"ok.py": "x = 1\n", "ratch_checks.py": manifest})

    result = PluginRegistry(configured=True).check(ws)

    assert result.state is State.VACUOUS
    assert result.findings == []
    assert result.examined_n == 0


def plugin_registry_should_ignore_shipped_manifest_instances_when_configured_is_false():
    manifest = (
        "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
        "CHECKS = [NoForbiddenLiteral(patterns=('ban[n]ed',), "
        "exclude_paths=('**',))]\n"
    )
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n", "ratch_checks.py": manifest},
        plugin_classes={"clean-tooth": _CleanTooth},
    )

    result = PluginRegistry().check(ws)

    assert result.state is State.PASS
    assert result.findings == []
