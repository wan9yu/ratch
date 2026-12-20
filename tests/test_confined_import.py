import importlib

import pytest

from ratch.registry import discover
from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites

ConfinedImport = importlib.import_module(
    "ratch.checks.confined_import"
).ConfinedImport


def confined_import_should_be_vacuous_when_no_name_is_configured():
    ws = FakeWorkspace(files={"app.py": "import asyncio\n"})

    result = ConfinedImport().check(ws)

    assert result.state is State.VACUOUS
    assert result.examined_n == 0


def confined_import_should_fail_when_a_confined_module_is_imported():
    ws = FakeWorkspace(files={"app.py": "import asyncio\n"})

    result = ConfinedImport(names=("asyncio",)).check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("confined-import", "app.py", "asyncio")
        for f in result.findings
    )


def confined_import_should_pass_when_the_import_is_in_allow_paths():
    ws = FakeWorkspace(files={
        "_procwait.py": "import asyncio\n",
        "app.py": "x = 1\n",
    })

    result = ConfinedImport(
        names=("asyncio",), allow_paths=("_procwait.py",),
    ).check(ws)

    assert result.state is State.PASS


def confined_import_should_fail_when_the_module_is_imported_under_an_alias():
    ws = FakeWorkspace(files={"app.py": "import asyncio as aio\n"})

    result = ConfinedImport(names=("asyncio",)).check(ws)

    assert result.state is State.FAIL


def confined_import_should_fail_when_pidfd_open_is_called():
    ws = FakeWorkspace(files={"app.py": "import os\nos.pidfd_open(1)\n"})

    result = ConfinedImport(attrs=("os.pidfd_open",)).check(ws)

    assert result.state is State.FAIL


def confined_import_should_bite_its_plants_when_checked_against_its_own_fixture(tmp_path):
    check = ConfinedImport(names=("asyncio",))

    assert_bites(check, tmp_path)

    assert check.id


def confined_import_should_be_discoverable_when_registered_as_an_entry_point():
    catalog = discover()

    loaded = catalog.get("confined-import")

    assert loaded is ConfinedImport


def confined_import_should_fail_when_a_confined_module_arrives_through_a_from_import():
    ws = FakeWorkspace(files={"app.py": "from urllib import request\n"})

    result = ConfinedImport(names=("urllib.request",)).check(ws)

    assert result.state is State.FAIL
    assert [f.anchor for f in result.findings] == ["urllib.request"]


def confined_import_should_fail_when_a_from_imported_submodule_calls_a_confined_attr():
    ws = FakeWorkspace(files={
        "app.py": "from urllib import request\nrequest.urlopen('https://x')\n",
    })

    result = ConfinedImport(attrs=("urllib.request.urlopen",)).check(ws)

    assert result.state is State.FAIL


def confined_import_should_pass_when_an_attr_name_matches_but_the_module_path_differs():
    ws = FakeWorkspace(files={
        "app.py": "from os import path\npath.unlink('x')\n",
    })

    result = ConfinedImport(attrs=("os.unlink",)).check(ws)

    assert result.state is State.PASS


def confined_import_should_skip_attrs_inside_allow_paths_when_scope_is_default():
    ws = FakeWorkspace(files={
        "pure.py": "import os\nos.getenv('X')\n",
        "app.py": "x = 1\n",
    })

    result = ConfinedImport(
        attrs=("os.getenv",), allow_paths=("pure.py",),
    ).check(ws)

    assert result.state is State.PASS


def confined_import_should_fail_when_an_allowed_path_calls_a_confined_attr_with_everywhere_scope():
    ws = FakeWorkspace(files={
        "pure.py": "import os\nos.getenv('X')\n",
        "app.py": "x = 1\n",
    })

    result = ConfinedImport(
        attrs=("os.getenv",), allow_paths=("pure.py",),
        attrs_scope="everywhere",
    ).check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("confined-import", "pure.py", "getenv")
        for f in result.findings
    )


def confined_import_should_keep_names_confined_when_attrs_scope_is_everywhere():
    ws = FakeWorkspace(files={
        "pure.py": "import asyncio\nimport os\nos.getenv('X')\n",
        "app.py": "x = 1\n",
    })

    result = ConfinedImport(
        names=("asyncio",), attrs=("os.getenv",),
        allow_paths=("pure.py",), attrs_scope="everywhere",
    ).check(ws)

    assert result.state is State.FAIL
    assert [f.identity for f in result.findings] == [
        ("confined-import", "pure.py", "getenv"),
    ]


def confined_import_should_reject_an_unknown_attrs_scope_when_constructed():
    check_kwargs = {"attrs": ("os.getenv",), "attrs_scope": "inside-out"}

    with pytest.raises(ValueError) as raised:
        ConfinedImport(**check_kwargs)

    assert "attrs_scope" in str(raised.value)
