import pytest

from ratch.checks.forbidden_literal import NoForbiddenLiteral
from ratch.registry import discover, load_manifest, resolve_root


def discover_should_resolve_no_forbidden_literal_when_the_package_is_installed():
    loaded = discover()

    actual_plugin = loaded['no-forbidden-literal']

    expected_plugin = NoForbiddenLiteral
    assert actual_plugin is expected_plugin


def load_manifest_should_return_no_checks_when_no_manifest_exists(tmp_path):
    checks = load_manifest(tmp_path)

    actual_count = len(checks)

    assert actual_count == 0


def resolve_root_should_walk_up_to_the_repository_root_when_start_is_a_subdirectory(tmp_path):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    sub = repo / "pkg" / "sub"
    sub.mkdir(parents=True)

    actual_root = resolve_root(sub)

    assert actual_root == repo


def resolve_root_should_prefer_a_nearer_manifest_when_one_exists(tmp_path):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    inner = repo / "pkg"
    inner.mkdir()
    (inner / "ratch_checks.py").write_text("CHECKS = []\n")

    actual_root = resolve_root(inner)

    assert actual_root == inner


def resolve_root_should_return_the_start_when_no_marker_exists(tmp_path):
    start = tmp_path / "plain"
    start.mkdir()

    actual_root = resolve_root(start)

    assert actual_root == start


def no_forbidden_literal_should_raise_when_min_surface_is_zero():
    check_kwargs = {"min_surface": 0}

    with pytest.raises(ValueError) as raised:
        NoForbiddenLiteral(**check_kwargs)

    assert "min_surface must be >= 1" in str(raised.value)


def load_manifest_should_return_manifest_checks_when_a_manifest_module_exists(tmp_path):
    manifest = tmp_path / "ratch_checks.py"
    manifest.write_text('CHECKS = ["from-manifest-sentinel"]\n', encoding="utf-8")

    checks = load_manifest(tmp_path)

    assert checks == ["from-manifest-sentinel"]


def the_example_manifest_should_gate_on_the_forbidden_literal_check_when_read_from_examples():
    import importlib
    import importlib.util

    ROOT = importlib.import_module("tests.repo_root").ROOT
    spec = importlib.util.spec_from_file_location(
        "example_manifest", ROOT / "examples" / "ratch_checks.py"
    )
    if spec is None or spec.loader is None:
        raise AssertionError("could not load example manifest")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert len(module.CHECKS) == 1
    assert isinstance(module.CHECKS[0], NoForbiddenLiteral)


def the_pre_commit_hook_should_invoke_the_staged_gate_when_the_hook_file_is_read():
    import importlib
    ROOT = importlib.import_module("tests.repo_root").ROOT
    banned = "cl" + "aude"
    text = (ROOT / "hooks" / "pre-commit").read_text()

    body = [line for line in text.splitlines() if line.strip()]

    assert body[0].startswith("#!")
    assert "python3 -m ratch check --staged" in text
    assert banned not in text


def the_readme_should_declare_what_ratch_never_gates_when_the_authored_fence_is_present():
    import importlib
    ROOT = importlib.import_module("tests.repo_root").ROOT
    banned = "cl" + "aude"
    text = (ROOT / "README.md").read_text()

    for phrase in ("naming quality", "abstraction quality",
                   "prose quality", "test meaningfulness"):
        assert phrase in text

    assert banned not in text
    padded = f" {text.lower()} "
    assert not any(f" {pronoun} " in padded for pronoun in ("i", "we", "our", "my"))
    for name in discover():
        assert name in text


def the_package_docstring_should_state_the_single_source_of_truth_decision_when_ratch_is_imported():
    import ratch

    doc = ratch.__doc__ or ""

    assert "SSOT" in doc
    assert "copied fact rots" in doc


def shipped_checks_should_not_declare_the_removed_metadata_when_discovered():
    removed = ("tier", "scope", "confidence", "proven_in")
    catalog = discover()

    actual = {
        name: [attr for attr in removed if hasattr(cls, attr)]
        for name, cls in catalog.items()
    }

    assert all(not found for found in actual.values())


def the_pre_commit_hooks_yaml_should_match_the_hook_script_when_read():
    import importlib
    ROOT = importlib.import_module("tests.repo_root").ROOT
    script = (ROOT / "hooks" / "pre-commit").read_text()
    yaml_text = (ROOT / ".pre-commit-hooks.yaml").read_text()

    script_tokens = [
        token.replace("python3", "python")
        for token in script.splitlines()[-1].split()[1:]
    ]
    entry_tokens = [
        line.split(":", 1)[1].strip()
        for line in yaml_text.splitlines()
        if line.strip().startswith("entry:")
    ][0].split()

    assert script_tokens == entry_tokens
    assert "--require-checks" in entry_tokens
    for field in (
        "language: python", "pass_filenames: false", "always_run: true",
        "require_serial: true", "stages: [pre-commit]",
    ):
        assert field in yaml_text
