import base64
import importlib
import importlib.util
import json

from tests.repo_root import ROOT

_SPEC = importlib.util.spec_from_file_location(
    "adopters_tool", ROOT / "tools" / "adopters.py",
)
assert _SPEC is not None and _SPEC.loader is not None
_TOOL = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_TOOL)

_CHECKOUT_SHA = "fbc6f3992d24b796d5a048ff273f7fcc4a7b6c09"
_SETUP_SHA = "ece7cb06caefa5fff74198d8649806c4678c61a1"


def _minimal_repo(tmp_path, version="0.2.5"):
    docs = tmp_path / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    (tmp_path / "pyproject.toml").write_text(
        f'[project]\nversion = "{version}"\n', encoding="utf-8",
    )
    registry = {
        "schema_version": 1,
        "adopters": [{
            "name": "example",
            "repo": "owner/example",
            "kind": "maintainer",
            "usage": "gate",
            "manifest": "ratch_checks.py",
            "workflow": ".github/workflows/ci.yml",
            "pin_source": ".github/workflows/ci.yml",
            "ratch_pin": f"ratch=={version}",
            "verified": "2026-01-02",
        }],
    }
    (docs / "adopters.json").write_text(
        json.dumps(registry), encoding="utf-8",
    )
    template = (
        "# Adopters\n\n<!-- ratch:adopters -->\n"
        "<!-- ratch:adopters:end -->\n\n"
        "```yaml\n      - run: pip install ratch==0.2.5\n```\n"
    )
    (docs / "adopters.md").write_text(template, encoding="utf-8")
    _TOOL.write(tmp_path)
    return tmp_path


def _public_fetch(url, token=None):
    if "/contents/" in url:
        return {
            "type": "file",
            "content": base64.b64encode(
                b"ratch==0.2.5 ratch==0.2.6 ratch==0.2.10 ratch==0.2.11 ratch==0.3.0 ratch==0.4.1"
            ).decode("ascii"),
        }
    return {"private": False, "archived": False, "default_branch": "main"}


def _private_fetch(url, token=None):
    return {"private": True, "archived": False, "default_branch": "main"}


def _archived_fetch(url, token=None):
    return {"private": False, "archived": True, "default_branch": "main"}


def _missing_content_fetch(url, token=None):
    if "/contents/" in url:
        return {"type": "file"}
    return {"private": False, "archived": False, "default_branch": "main"}


def _wrong_pin_fetch(url, token=None):
    if "/contents/" in url:
        return {
            "type": "file",
            "content": base64.b64encode(b"no pin here").decode("ascii"),
        }
    return {"private": False, "archived": False, "default_branch": "main"}


def adopters_tool_should_pass_check_when_repository_outputs_are_current():
    root = _TOOL.ROOT

    errors = _TOOL.check(root)

    assert errors == []


def adopters_tool_should_render_badges_and_table_when_registry_is_loaded():
    data = _TOOL.load_registry(ROOT / "docs" / "adopters.json")

    gated = json.loads(_TOOL.render_gated_badge())
    adopters = json.loads(_TOOL.render_adopters_badge(data))
    table = _TOOL.render_table(data)

    assert gated == {
        "schemaVersion": 1, "label": "ratch",
        "message": "gated", "color": "2f6f4e",
    }
    assert adopters["message"] == "3 maintainer · 0 external"
    assert "argus-redact" in table
    assert "tremor" in table
    assert "Listed: 3 · maintainer 3 · external 0 · gate 2 · tool 1" in table


def adopters_tool_should_allow_tool_entries_when_pins_are_omitted():
    data = {
        "schema_version": 1,
        "adopters": [{
            "name": "report-tool",
            "repo": "owner/report-tool",
            "kind": "external",
            "usage": "tool",
            "link": "bin/tool.py",
            "verified": "2026-01-02",
        }],
    }

    _TOOL.validate_registry(data)
    badge = json.loads(_TOOL.render_adopters_badge(data))
    table = _TOOL.render_table(data)

    assert badge["message"] == "0 maintainer · 1 external"
    assert "bin/tool.py" in table


def adopters_tool_should_reject_invalid_registries_when_validation_runs():
    good = {
        "name": "example",
        "repo": "owner/example",
        "kind": "maintainer",
        "usage": "gate",
        "manifest": "ratch_checks.py",
        "workflow": ".github/workflows/ci.yml",
        "pin_source": ".github/workflows/ci.yml",
        "ratch_pin": "ratch==0.2.5",
        "verified": "2026-01-02",
    }
    cases = [
        {"schema_version": 2, "adopters": [good]},
        {"schema_version": 1, "adopters": [
            good, dict(good, name="other"),
        ]},
        {"schema_version": 1, "adopters": [dict(good, kind="vendor")]},
        {"schema_version": 1, "adopters": [dict(good, usage="ci")]},
        {"schema_version": 1, "adopters": [
            {k: v for k, v in good.items() if k != "manifest"},
        ]},
        {"schema_version": 1, "adopters": [
            dict(good, verified="2026-1-2"),
        ]},
        {"schema_version": 1, "adopters": [
            dict(good, manifest="../escape.py"),
        ]},
        {"schema_version": 1, "adopters": [dict(good, note="extra")]},
        {"schema_version": 1, "adopters": [
            good, dict(good, repo="owner/other"),
        ]},
    ]

    errors = []
    for data in cases:
        try:
            _TOOL.validate_registry(data)
        except ValueError as exc:
            errors.append(str(exc))

    assert len(errors) == len(cases)


def adopters_tool_should_report_stale_outputs_when_derived_files_change(tmp_path):
    root = _minimal_repo(tmp_path)
    badge = root / "docs" / "badge" / "adopters.json"
    badge.write_text("{}", encoding="utf-8")

    errors = _TOOL.check(root)

    assert any(
        "docs/badge/adopters.json: stale" in error for error in errors
    )


def adopters_tool_should_report_pin_drift_when_snippet_differs_from_project_version(tmp_path):
    root = _minimal_repo(tmp_path, version="0.2.5")
    (root / "pyproject.toml").write_text(
        '[project]\nversion = "9.9.9"\n', encoding="utf-8",
    )

    errors = _TOOL.check(root)

    assert any("ratch==9.9.9" in error for error in errors)


def adopters_tool_should_verify_live_entries_when_github_api_is_public():
    data = _TOOL.load_registry(ROOT / "docs" / "adopters.json")

    failures = _TOOL.verify_live(data, fetch=_public_fetch)

    assert failures == []


def adopters_tool_should_report_live_failures_when_repositories_are_private():
    data = _TOOL.load_registry(ROOT / "docs" / "adopters.json")

    failures = _TOOL.verify_live(data, fetch=_private_fetch)

    assert len(failures) == 3
    assert all("not public" in failure for failure in failures)


def adopters_tool_should_report_live_failures_when_repositories_are_archived():
    data = _TOOL.load_registry(ROOT / "docs" / "adopters.json")

    failures = _TOOL.verify_live(data, fetch=_archived_fetch)

    assert len(failures) == 3
    assert all("archived" in failure for failure in failures)


def adopters_tool_should_report_live_failures_when_content_is_unavailable():
    data = _TOOL.load_registry(ROOT / "docs" / "adopters.json")

    failures = _TOOL.verify_live(data, fetch=_missing_content_fetch)

    assert len(failures) == 3
    assert all("content unavailable" in failure for failure in failures)


def adopters_tool_should_report_live_failures_when_pin_is_absent():
    data = _TOOL.load_registry(ROOT / "docs" / "adopters.json")

    failures = _TOOL.verify_live(data, fetch=_wrong_pin_fetch)

    assert len(failures) == 2
    assert all("not found in" in failure for failure in failures)


def adopters_tool_should_pin_actions_and_limit_permissions_when_workflows_are_read():
    root = _TOOL.ROOT

    validate = (root / ".github" / "workflows" / "adopters.yml").read_text(
        encoding="utf-8",
    )
    live = (root / ".github" / "workflows" / "adopters-live.yml").read_text(
        encoding="utf-8",
    )

    assert _CHECKOUT_SHA in validate and _CHECKOUT_SHA in live
    assert _SETUP_SHA in validate and _SETUP_SHA in live
    assert "python -m pip install pytest" in validate
    assert "tools/adopters.py --check" in validate
    assert "tools/adopters.py --verify-live" in live
    assert "contents: read" in validate
    assert "issues: write" in live
    assert "pull_request_target" not in validate
    assert "pull_request_target" not in live
    assert "schedule:" in live and "workflow_dispatch:" in live
    assert "GH_TOKEN" in live


def adopters_tool_should_render_badge_snippets_when_docs_are_read():
    root = _TOOL.ROOT

    adopters_doc = (root / "docs" / "adopters.md").read_text(encoding="utf-8")
    readme = (root / "README.md").read_text(encoding="utf-8")
    readme_zh = (root / "README.zh.md").read_text(encoding="utf-8")

    assert "docs/badge/gated.json" in adopters_doc
    assert "docs/badge/adopters.json" in readme
    assert "docs/badge/adopters.json" in readme_zh
    assert "ratch_checks.py" in adopters_doc


def _stale_pin_fetch(url, token=None):
    if "/contents/" in url:
        return {
            "type": "file",
            "content": base64.b64encode(b"ratch==0.2.9").decode("ascii"),
        }
    return {"private": False, "archived": False, "default_branch": "main"}


def adopters_tool_should_warn_when_the_registry_pin_is_stale():
    data = _TOOL.load_registry(ROOT / "docs" / "adopters.json")
    warnings = []

    failures = _TOOL.verify_live(
        data, fetch=_stale_pin_fetch, warnings=warnings,
    )

    assert failures == []
    assert len(warnings) >= 1
    assert all("stale registry pin" in warning for warning in warnings)
