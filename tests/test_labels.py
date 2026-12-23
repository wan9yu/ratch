import json

import pytest

from ratch.checks.forbidden_literal import NoForbiddenLiteral
from ratch.check import labelled
from ratch.registry import load_manifest_source
from ratch.result import State, resolve_labels
from ratch.runner import Runner
from ratch.testing import FakeWorkspace, make_tmp_repo
from ratch.cli import main


def labels_should_resolve_stable_labels_when_manifest_order_changes():
    first = labelled(NoForbiddenLiteral(patterns=("aa",)), "alpha")
    second = labelled(NoForbiddenLiteral(patterns=("bb",)), "beta")

    forward = resolve_labels([first, second])
    reversed_labels = resolve_labels([second, first])

    assert forward == ["alpha", "beta"]
    assert reversed_labels == ["beta", "alpha"]


def labels_should_keep_labelled_siblings_stable_when_an_unlabeled_sibling_exists():
    labelled_check = labelled(
        NoForbiddenLiteral(patterns=("aa",)), "docs-check",
    )
    unlabeled = NoForbiddenLiteral(patterns=("bb",))

    labels = resolve_labels([labelled_check, unlabeled])

    assert labels == ["docs-check", "no-forbidden-literal"]


def labels_should_number_duplicate_instances_when_labels_are_absent():
    checks = [
        NoForbiddenLiteral(patterns=("aa",)),
        NoForbiddenLiteral(patterns=("bb",)),
    ]

    labels = resolve_labels(checks)

    assert labels == ["no-forbidden-literal#1", "no-forbidden-literal#2"]


def labels_should_reject_invalid_explicit_labels_when_resolved():
    from ratch.checks.first_person import NoFirstPerson

    empty = NoForbiddenLiteral(patterns=("aa",))
    setattr(empty, "label", "")
    cases = [
        [empty],
        [
            labelled(NoForbiddenLiteral(patterns=("aa",)), "same"),
            labelled(NoForbiddenLiteral(patterns=("bb",)), "same"),
        ],
        [
            labelled(NoForbiddenLiteral(patterns=("aa",)), "no-first-person"),
            NoFirstPerson(),
        ],
    ]
    errors = []
    for checks in cases:
        try:
            resolve_labels(checks)
        except ValueError as exc:
            errors.append(str(exc))

    assert len(errors) == len(cases)


def labels_should_reject_a_duplicate_label_manifest_when_loading():
    manifest = (
        "from ratch.check import labelled\n"
        "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
        "CHECKS = [\n"
        "    labelled(NoForbiddenLiteral(patterns=('aa',)), 'dup'),\n"
        "    labelled(NoForbiddenLiteral(patterns=('bb',)), 'dup'),\n"
        "]\n"
    )

    with pytest.raises(ValueError) as raised:
        load_manifest_source(manifest, "ratch_label_dup")

    assert "duplicate check label" in str(raised.value)


def labels_should_report_stable_labels_in_json_when_manifest_order_reverses(tmp_path, monkeypatch, capsys):
    first = (
        "from ratch.check import labelled\n"
        "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
        "CHECKS = [\n"
        "    labelled(NoForbiddenLiteral(patterns=('aa',)), 'alpha'),\n"
        "    labelled(NoForbiddenLiteral(patterns=('bb',)), 'beta'),\n"
        "]\n"
    )
    second = (
        "from ratch.check import labelled\n"
        "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
        "CHECKS = [\n"
        "    labelled(NoForbiddenLiteral(patterns=('bb',)), 'beta'),\n"
        "    labelled(NoForbiddenLiteral(patterns=('aa',)), 'alpha'),\n"
        "]\n# reversed order with extra bytes\n"
    )
    repo = make_tmp_repo(tmp_path, {
        "a.py": "aa\n",
        "ratch_checks.py": first,
    })
    monkeypatch.chdir(repo)

    code_one = main(["check", "--format", "json"])
    first_report = json.loads(capsys.readouterr().out)
    (repo / "ratch_checks.py").write_text(second, encoding="utf-8")
    code_two = main(["check", "--format", "json"])
    second_report = json.loads(capsys.readouterr().out)

    assert code_one == 1
    assert code_two == 1
    assert [e["label"] for e in first_report["entries"]] == [
        "alpha", "beta",
    ]
    assert [e["label"] for e in second_report["entries"]] == [
        "beta", "alpha",
    ]
