import json

import pytest

from ratch.checks.ai_signatures import NoAiSignatures
from ratch.result import Finding, Result, State
from ratch.reporter import report_to_dict
from ratch.runner import Runner
from ratch.testing import FakeWorkspace
from tests.repo_root import ROOT


def _load(name):
    return json.loads((ROOT / "schema" / name).read_text(encoding="utf-8"))


def _validate(schema, value, root, path="$"):
    errors = []
    if "$ref" in schema:
        ref = schema["$ref"]
        assert ref.startswith("#/")
        target = root
        for part in ref[2:].split("/"):
            target = target[part]
        return _validate(target, value, root, path)
    if "type" in schema:
        allowed = schema["type"]
        if not isinstance(allowed, list):
            allowed = [allowed]
        ok = False
        for kind in allowed:
            if kind == "object" and isinstance(value, dict):
                ok = True
            elif kind == "array" and isinstance(value, list):
                ok = True
            elif kind == "string" and isinstance(value, str):
                ok = True
            elif kind == "boolean" and isinstance(value, bool):
                ok = True
            elif (
                kind == "integer"
                and isinstance(value, int)
                and not isinstance(value, bool)
            ):
                ok = True
            elif kind == "null" and value is None:
                ok = True
        if not ok:
            return [f"{path}: type {type(value).__name__} not in {allowed}"]
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} not in enum")
    if "minimum" in schema and isinstance(value, (int, float)) and not isinstance(value, bool):
        if value < schema["minimum"]:
            errors.append(f"{path}: below minimum")
    if "maximum" in schema and isinstance(value, (int, float)) and not isinstance(value, bool):
        if value > schema["maximum"]:
            errors.append(f"{path}: above maximum")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing {key}")
        for key, subschema in schema.get("properties", {}).items():
            if key in value:
                errors.extend(_validate(subschema, value[key], root, f"{path}.{key}"))
    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            errors.extend(_validate(schema["items"], item, root, f"{path}[{index}]"))
    return errors


def _sample_report():
    return {
        "schema_version": 1,
        "ratch_version": "0.2.10",
        "view": "worktree",
        "exit_code": 1,
        "entries": [
            {
                "check_id": "gate-a", "label": "gate-a", "kind": "gate",
                "state": "FAIL", "examined_n": 1, "skipped_n": 0,
                "unparseable_n": 0,
                "findings": [{
                    "rule_id": "gate-a", "path": "a.py", "anchor": "x",
                    "line": 2, "count": 1, "message": "hit",
                }],
                "measured": {
                    "value": "3", "state": "MEASURED", "source": "s",
                    "measured_at": "2026-12-24", "threshold": None,
                },
                "diagnostic": "",
            },
            {
                "check_id": "eye-a", "label": "eye-a", "kind": "eye",
                "state": "PASS", "examined_n": 0, "skipped_n": 0,
                "unparseable_n": 0, "findings": [],
                "measured": None, "diagnostic": "",
            },
            {
                "check_id": "meta-a", "label": "meta-a", "kind": "meta",
                "state": "ERROR", "examined_n": 0, "skipped_n": 0,
                "unparseable_n": 0, "findings": [],
                "measured": None, "diagnostic": "boom",
            },
        ],
    }


def _sample_diff():
    return {
        "schema_version": 1, "ratch_version": "0.2.10",
        "regressions": True,
        "new": [{
            "label": "g", "rule_id": "g", "path": "a.py",
            "anchor": "x", "count_delta": 2,
        }],
        "resolved": [{
            "label": "g", "rule_id": "g", "path": "a.py",
            "anchor": "y", "count_delta": -1,
        }],
        "state_changes": [{
            "label": "g", "from_state": None, "to_state": "FAIL",
            "from_kind": None, "to_kind": "gate",
        }],
        "vanished": ["old"],
        "eyes": [{
            "label": "e", "from_state": "PASS", "to_state": None,
        }],
    }


def contract_schema_should_validate_sample_reports_when_loaded():
    report_schema = _load("report-v1.json")
    diff_schema = _load("diff-v1.json")

    report_errors = _validate(report_schema, _sample_report(), report_schema)
    diff_errors = _validate(diff_schema, _sample_diff(), diff_schema)

    assert report_errors == []
    assert diff_errors == []


class SampleCheck:
    id = "sample"
    kind = "gate"
    min_surface = 1

    def check(self, ws):
        return Result(
            "sample", State.FAIL, examined_n=1,
            findings=[Finding("sample", "a.py", "anchor", line=3, count=2, message="m")],
        )


def contract_schema_should_validate_real_reporter_output_when_check_runs():
    report = Runner(use_nice=False).run(
        [SampleCheck()], FakeWorkspace(files={"a.py": "x = 1\n"}),
    )
    data = report_to_dict(report, ratch_version="test")
    schema = _load("report-v1.json")

    errors = _validate(schema, data, schema)

    assert errors == []


def contract_schema_should_reject_invalid_values_when_checked():
    report_schema = _load("report-v1.json")
    diff_schema = _load("diff-v1.json")
    bad_report = _sample_report()
    bad_report["entries"][0]["findings"][0]["count"] = True
    bad_report["entries"][0]["state"] = "WARN"
    bad_report["entries"][0].pop("examined_n")
    bad_diff = _sample_diff()
    bad_diff["resolved"][0]["count_delta"] = 0

    report_errors = _validate(report_schema, bad_report, report_schema)
    diff_errors = _validate(diff_schema, bad_diff, diff_schema)

    assert report_errors
    assert diff_errors


def contract_schema_should_link_docs_when_read():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    readme_zh = (ROOT / "README.zh.md").read_text(encoding="utf-8")

    contract = (ROOT / "CONTRACT.md").read_text(encoding="utf-8")

    assert "CONTRACT.md" in readme
    assert "schema/report-v1.json" in readme
    assert "CONTRACT.md" in readme_zh
    assert "schema/diff-v1.json" in readme_zh
    assert "WARN" in contract


def discovery_schemas_should_validate_documents_when_checked():
    list_schema = _load("discovery-list-v1.json")
    describe_schema = _load("discovery-describe-v1.json")
    error_schema = _load("discovery-error-v1.json")

    listed = {
        "schema_version": 1, "ratch_version": "0.3.1",
        "entries": [
            {"name": "loc-cap", "kind": "gate", "status": "catalog"},
            {"name": "local-gate", "kind": "gate", "status": "enabled",
             "source": "manifest"},
        ],
        "manifest_error": "bad manifest",
    }
    described = {
        "schema_version": 1, "ratch_version": "0.3.1",
        "name": "local-gate", "kind": "gate", "doc": "Local check",
        "signature": "()", "source": "manifest",
    }
    error_doc = {"schema_version": 1, "error": "boom"}

    assert _validate(list_schema, listed, list_schema) == []
    assert _validate(describe_schema, described, describe_schema) == []
    assert _validate(error_schema, error_doc, error_schema) == []


def discovery_schemas_should_reject_invalid_documents_when_checked():
    list_schema = _load("discovery-list-v1.json")
    describe_schema = _load("discovery-describe-v1.json")
    error_schema = _load("discovery-error-v1.json")

    bad_list = {"schema_version": 2, "ratch_version": "x", "entries": []}
    bad_describe = {
        "schema_version": 1, "ratch_version": "x", "name": "n",
        "kind": "gate", "doc": "d",
    }
    bad_error = {"schema_version": 1, "error": 3}

    assert _validate(list_schema, bad_list, list_schema)
    assert _validate(describe_schema, bad_describe, describe_schema)
    assert _validate(error_schema, bad_error, error_schema)
