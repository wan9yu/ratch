"""Behavior specs for the ratch command-line adapter."""
import json
import os

import pytest

from ratch.cli import main
from ratch.registry import discover
from ratch.testing import make_tmp_repo

_MANIFEST = (
    "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
    "CHECKS = [NoForbiddenLiteral(patterns=('cl[a]ude',))]\n"
)


def main_should_return_one_when_the_repo_has_a_violation(tmp_path, monkeypatch):
    banned = "cl" + "aude"
    repo = make_tmp_repo(tmp_path, {
        "pkg/mod.py": f'MARK = "{banned}"\n',
        "ratch_checks.py": _MANIFEST,
    })
    monkeypatch.chdir(repo)
    monkeypatch.setattr(os, "nice", lambda n: None)

    code = main(["check"])

    assert code == 1


def main_should_return_zero_when_the_repo_is_clean(tmp_path, monkeypatch):
    repo = make_tmp_repo(tmp_path, {
        "pkg/mod.py": "MARK = 'clean'\n",
        "ratch_checks.py": _MANIFEST,
    })
    monkeypatch.chdir(repo)
    monkeypatch.setattr(os, "nice", lambda n: None)

    code = main(["check"])

    assert code == 0


def main_should_list_discovered_plugins_when_invoked_with_list(
    tmp_path, monkeypatch, capsys,
):
    repo = make_tmp_repo(tmp_path, {"pkg/mod.py": "x = 1\n"})
    monkeypatch.chdir(repo)
    niced = []
    monkeypatch.setattr(os, "nice", lambda n: niced.append(n))

    code = main(["list"])
    out = capsys.readouterr().out
    lines = [line for line in out.splitlines() if line.strip()]
    names = [line.split()[0] for line in lines]

    assert code == 0
    assert niced == []
    assert set(names) == set(discover())
    assert names == sorted(names)
    width = max([24, *(len(name) for name in names)]) + 1
    labels = {}
    for line in lines:
        name, label = line.split()
        assert line == f"{name:<{width}}{label}"
        labels[name] = label
    assert set(labels.values()) <= {"enabled", "catalog", "meta"}
    assert labels["no-forbidden-literal"] == "catalog"
    assert labels["no-external-font-cdn"] == "catalog"
    assert labels["plugin-registry"] == "meta"


def main_should_describe_a_plugin_when_the_id_is_known(monkeypatch, capsys):
    import ratch.cli as cli_mod
    niced = []
    monkeypatch.setattr(os, "nice", lambda n: niced.append(n))
    def boom(*_a, **_k):
        raise AssertionError("Workspace")
    monkeypatch.setattr(cli_mod, "Workspace", boom)

    code = main(["describe", "no-forbidden-literal"])
    out = capsys.readouterr().out

    assert code == 0
    assert niced == []
    assert "Rule:" in out
    assert "Not this:" in out
    sig_lines = [line for line in out.splitlines() if line.startswith("(")]
    assert sig_lines and "self" not in sig_lines[0]


def main_should_return_three_when_the_describe_id_is_unknown(capsys):
    code = main(["describe", "no-such-check"])

    err = capsys.readouterr().err

    assert code == 3
    assert "no-such-check" in err


def main_should_print_a_zero_check_line_when_no_manifest_exists(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(os, "nice", lambda n: None)

    code = main(["check"])

    captured = capsys.readouterr()
    assert code == 0
    assert f"no ratch_checks.py at {tmp_path.resolve()}" in captured.err


def main_should_print_a_zero_check_line_when_the_manifest_defines_no_checks(tmp_path, monkeypatch, capsys):
    (tmp_path / "ratch_checks.py").write_text("CHECKS = []\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(os, "nice", lambda n: None)

    code = main(["check"])

    captured = capsys.readouterr()
    assert code == 0
    assert "defines no checks" in captured.err


def main_should_resolve_the_root_from_a_subdirectory_when_no_manifest_exists(tmp_path, monkeypatch, capsys):
    (tmp_path / ".git").mkdir()
    sub = tmp_path / "pkg"
    sub.mkdir()
    monkeypatch.chdir(sub)
    monkeypatch.setattr(os, "nice", lambda n: None)

    code = main(["check"])

    captured = capsys.readouterr()
    assert code == 0
    assert f"no ratch_checks.py at {tmp_path.resolve()}" in captured.err


def main_should_mark_a_manifest_check_enabled_when_listing(tmp_path, monkeypatch, capsys):
    (tmp_path / "ratch_checks.py").write_text(_MANIFEST)
    monkeypatch.chdir(tmp_path)

    code = main(["list"])

    out = capsys.readouterr().out
    assert code == 0
    line = [row for row in out.splitlines()
            if row.startswith("no-forbidden-literal")][0]
    assert line.rstrip().endswith("enabled")


def main_should_report_a_manifest_load_failure_when_the_manifest_raises(tmp_path, monkeypatch, capsys):
    (tmp_path / "ratch_checks.py").write_text("raise RuntimeError('boom')\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(os, "nice", lambda n: None)

    code = main(["check"])

    captured = capsys.readouterr()
    assert code == 3
    assert "manifest load failed" in captured.err
    assert "RuntimeError: boom" in captured.err


def main_should_report_a_manifest_load_failure_when_listing(tmp_path, monkeypatch, capsys):
    (tmp_path / "ratch_checks.py").write_text("raise RuntimeError('boom')\n")
    monkeypatch.chdir(tmp_path)

    code = main(["list"])

    captured = capsys.readouterr()
    assert code == 3
    assert "manifest load failed" in captured.err


def main_should_exit_three_when_a_usage_error_occurs(capsys):
    with pytest.raises(SystemExit) as raised:
        main([])

    err = capsys.readouterr().err

    assert raised.value.code == 3
    assert "usage:" in err


def main_should_exit_three_when_an_unknown_flag_is_passed(capsys):
    with pytest.raises(SystemExit) as raised:
        main(["check", "--no-such-flag"])

    err = capsys.readouterr().err

    assert raised.value.code == 3
    assert "usage:" in err


def main_should_print_the_version_and_exit_zero_when_version_is_requested(capsys):
    with pytest.raises(SystemExit) as raised:
        main(["--version"])

    out = capsys.readouterr().out

    assert raised.value.code == 0
    assert out.startswith("ratch ")
    assert len(out.strip().split()) == 2


_MINIMAL_MANIFEST = (
    "from ratch.result import Result, State\n"
    "class Minimal:\n"
    "    id = 'minimal'\n"
    "    def check(self, ws):\n"
    "        return Result('minimal', State.PASS, examined_n=1)\n"
    "    def plants(self, ws):\n"
    "        return ()\n"
    "    def fixture(self, kit):\n"
    "        return None\n"
    "CHECKS = [Minimal()]\n"
)


def main_should_run_a_minimal_plugin_when_the_manifest_declares_one(tmp_path, monkeypatch, capsys):
    (tmp_path / "ratch_checks.py").write_text(_MINIMAL_MANIFEST)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(os, "nice", lambda n: None)

    code = main(["check"])
    out = capsys.readouterr().out

    assert code == 0
    assert "minimal: PASS" in out


def main_should_print_a_json_report_when_format_json_is_requested(tmp_path, monkeypatch, capsys):
    repo = make_tmp_repo(tmp_path, {
        "pkg/mod.py": "MARK = 'clean'\n",
        "ratch_checks.py": _MANIFEST,
    })
    monkeypatch.chdir(repo)
    monkeypatch.setattr(os, "nice", lambda n: None)

    code = main(["check", "--format", "json"])
    out = capsys.readouterr().out
    report = json.loads(out)

    assert code == 0
    assert report["schema_version"] == 1
    assert report["view"] == "worktree"
    assert report["exit_code"] == 0
    assert report["entries"][0]["check_id"] == "no-forbidden-literal"
    assert report["entries"][0]["kind"] == "gate"
    assert report["entries"][0]["label"] == "no-forbidden-literal"


def main_should_run_only_the_selected_check_when_only_is_passed(tmp_path, monkeypatch, capsys):
    manifest = (
        "from ratch.checks.loc_cap import LocCap\n"
        "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
        "CHECKS = [LocCap(), NoForbiddenLiteral(patterns=('ban[n]ed',))]\n"
    )
    repo = make_tmp_repo(tmp_path, {
        "a.py": "x = 1\n",
        "ratch_checks.py": manifest,
    })
    monkeypatch.chdir(repo)
    monkeypatch.setattr(os, "nice", lambda n: None)

    code = main(["check", "--only", "loc-cap"])
    out = capsys.readouterr().out

    assert code == 0
    assert "loc-cap: PASS" in out
    assert "no-forbidden-literal" not in out


def main_should_exit_three_when_only_names_an_unknown_check(tmp_path, monkeypatch, capsys):
    repo = make_tmp_repo(tmp_path, {
        "a.py": "x = 1\n",
        "ratch_checks.py": _MANIFEST,
    })
    monkeypatch.chdir(repo)
    monkeypatch.setattr(os, "nice", lambda n: None)

    code = main(["check", "--only", "no-such-check"])
    captured = capsys.readouterr()

    assert code == 3
    assert "unknown check id" in captured.err
    assert captured.out == ""


def main_should_print_a_json_error_document_when_only_names_an_unknown_check(tmp_path, monkeypatch, capsys):
    repo = make_tmp_repo(tmp_path, {
        "a.py": "x = 1\n",
        "ratch_checks.py": _MANIFEST,
    })
    monkeypatch.chdir(repo)
    monkeypatch.setattr(os, "nice", lambda n: None)

    code = main(["check", "--format", "json", "--only", "no-such-check"])
    captured = capsys.readouterr()
    report = json.loads(captured.out)

    assert code == 3
    assert report == {
        "schema_version": 1,
        "error": "unknown check id: no-such-check",
    }
    assert "unknown check id" in captured.err


def main_should_print_a_json_error_document_when_the_manifest_fails(tmp_path, monkeypatch, capsys):
    (tmp_path / "ratch_checks.py").write_text("raise RuntimeError('boom')\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(os, "nice", lambda n: None)

    code = main(["check", "--format", "json"])
    captured = capsys.readouterr()
    report = json.loads(captured.out)

    assert code == 3
    assert report["schema_version"] == 1
    assert "RuntimeError: boom" in report["error"]
    assert "manifest load failed" in captured.err


def main_should_emit_only_json_when_a_plugin_prints_during_a_json_run(tmp_path, monkeypatch, capsys):
    manifest = (
        "from ratch.result import Result, State\n"
        "class Noisy:\n"
        "    id = 'noisy'\n"
        "    def check(self, ws):\n"
        "        print('noise')\n"
        "        return Result('noisy', State.PASS, examined_n=1)\n"
        "    def plants(self, ws):\n"
        "        return ()\n"
        "    def fixture(self, kit):\n"
        "        return None\n"
        "CHECKS = [Noisy()]\n"
    )
    (tmp_path / "ratch_checks.py").write_text(manifest)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(os, "nice", lambda n: None)

    code = main(["check", "--format", "json"])
    out = capsys.readouterr().out
    report = json.loads(out)

    assert code == 0
    assert report["entries"][0]["check_id"] == "noisy"


def _boom_workspace(*_args, **_kwargs):
    raise RuntimeError("ws boom")


def main_should_print_a_json_error_document_when_the_workspace_fails(tmp_path, monkeypatch, capsys):
    import ratch.cli as cli_mod
    repo = make_tmp_repo(tmp_path, {
        "a.py": "x = 1\n",
        "ratch_checks.py": _MANIFEST,
    })
    monkeypatch.chdir(repo)
    monkeypatch.setattr(os, "nice", lambda n: None)
    monkeypatch.setattr(cli_mod, "Workspace", _boom_workspace)

    code = main(["check", "--format", "json"])
    captured = capsys.readouterr()
    report = json.loads(captured.out)

    assert code == 3
    assert report == {
        "schema_version": 1,
        "error": "RuntimeError: ws boom",
    }
    assert "ws boom" in captured.err


def main_should_run_all_duplicate_instances_when_only_selects_that_id(tmp_path, monkeypatch, capsys):
    manifest = (
        "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
        "CHECKS = [NoForbiddenLiteral(patterns=('tok[1]',)), "
        "NoForbiddenLiteral(patterns=('tok[2]',))]\n"
    )
    repo = make_tmp_repo(tmp_path, {
        "pkg/mod.py": "x = 1\n",
        "ratch_checks.py": manifest,
    })
    monkeypatch.chdir(repo)
    monkeypatch.setattr(os, "nice", lambda n: None)

    code = main(["check", "--only", "no-forbidden-literal"])
    out = capsys.readouterr().out

    assert code == 0
    assert "no-forbidden-literal#1: PASS" in out
    assert "no-forbidden-literal#2: PASS" in out


def main_should_print_an_empty_json_report_when_no_manifest_exists(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(os, "nice", lambda n: None)

    code = main(["check", "--format", "json"])
    captured = capsys.readouterr()
    report = json.loads(captured.out)

    assert code == 0
    assert report["entries"] == []
    assert report["exit_code"] == 0
    assert "no ratch_checks.py at" in captured.err


def main_should_print_a_json_catalog_when_list_format_json_is_requested(tmp_path, monkeypatch, capsys):
    repo = make_tmp_repo(tmp_path, {
        "a.py": "x = 1\n",
        "ratch_checks.py": _MANIFEST,
    })
    monkeypatch.chdir(repo)

    code = main(["list", "--format", "json"])
    out = capsys.readouterr().out
    report = json.loads(out)

    assert code == 0
    assert report["schema_version"] == 1
    assert isinstance(report["ratch_version"], str)
    names = [entry["name"] for entry in report["entries"]]
    assert names == sorted(names)
    entries = {entry["name"]: entry for entry in report["entries"]}
    assert entries["no-forbidden-literal"] == {
        "name": "no-forbidden-literal",
        "kind": "gate",
        "status": "enabled",
    }
    assert entries["no-external-font-cdn"]["status"] == "catalog"
    assert entries["exemption-growth"] == {
        "name": "exemption-growth",
        "kind": "meta",
        "status": "meta",
    }
    assert entries["commit-heatmap"]["kind"] == "eye"


def main_should_emit_catalog_entries_and_manifest_error_when_list_json_manifest_fails(tmp_path, monkeypatch, capsys):
    (tmp_path / "ratch_checks.py").write_text("raise RuntimeError('boom')\n")
    monkeypatch.chdir(tmp_path)

    code = main(["list", "--format", "json"])
    captured = capsys.readouterr()
    report = json.loads(captured.out)

    assert code == 3
    assert report["schema_version"] == 1
    assert "RuntimeError: boom" in report["manifest_error"]
    statuses = {entry["status"] for entry in report["entries"]}
    assert "enabled" not in statuses
    assert len(report["entries"]) == len(discover())
    assert "manifest load failed" in captured.err


def main_should_emit_only_json_when_a_manifest_prints_during_list_json(tmp_path, monkeypatch, capsys):
    (tmp_path / "ratch_checks.py").write_text("print('noise')\nCHECKS = []\n")
    monkeypatch.chdir(tmp_path)

    code = main(["list", "--format", "json"])
    out = capsys.readouterr().out
    report = json.loads(out)

    assert code == 0
    assert report["schema_version"] == 1
    assert len(report["entries"]) == len(discover())


def main_should_print_a_json_catalog_without_manifest_error_when_no_manifest_exists(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    code = main(["list", "--format", "json"])
    captured = capsys.readouterr()
    report = json.loads(captured.out)

    assert code == 0
    assert "manifest_error" not in report
    assert report["entries"]


def main_should_print_a_json_description_when_describe_format_json_is_requested(capsys):
    name = "no-forbidden-literal"

    code = main(["describe", name, "--format", "json"])
    out = capsys.readouterr().out
    report = json.loads(out)

    assert code == 0
    assert report["schema_version"] == 1
    assert report["name"] == name
    assert report["kind"] == "gate"
    assert "Rule:" in report["doc"]
    assert "Not this:" in report["doc"]
    assert report["signature"].startswith("(")
    assert "self" not in report["signature"]


def main_should_print_a_json_error_when_describe_id_is_unknown(capsys):
    name = "no-such-check"

    code = main(["describe", name, "--format", "json"])
    captured = capsys.readouterr()
    report = json.loads(captured.out)

    assert code == 3
    assert report == {
        "schema_version": 1,
        "error": f"unknown check: {name}",
    }
    assert f"unknown check: {name}" in captured.err


def main_should_populate_line_in_json_when_a_content_finding_has_a_line(tmp_path, monkeypatch, capsys):
    banned = "cl" + "aude"
    repo = make_tmp_repo(tmp_path, {
        "pkg/mod.py": f"x = 1\n# {banned}\n",
        "ratch_checks.py": _MANIFEST,
    })
    monkeypatch.chdir(repo)
    monkeypatch.setattr(os, "nice", lambda n: None)

    code = main(["check", "--format", "json"])
    report = json.loads(capsys.readouterr().out)

    assert code == 1
    finding = report["entries"][0]["findings"][0]
    assert finding["line"] == 2


def main_should_keep_line_null_in_json_when_a_finding_is_path_level(tmp_path, monkeypatch, capsys):
    banned = "cl" + "aude"
    repo = make_tmp_repo(tmp_path, {
        f"pkg/{banned}_helper.py": "x = 1\n",
        "ratch_checks.py": _MANIFEST,
    })
    monkeypatch.chdir(repo)
    monkeypatch.setattr(os, "nice", lambda n: None)

    code = main(["check", "--format", "json"])
    report = json.loads(capsys.readouterr().out)

    assert code == 1
    finding = report["entries"][0]["findings"][0]
    assert finding["line"] is None
