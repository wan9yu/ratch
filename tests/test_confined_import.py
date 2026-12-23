import importlib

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


def confined_import_should_fail_when_attrs_are_banned_inside_allow_paths():
    ws = FakeWorkspace(files={
        "pkg/pure/run.py": "import os\nos.getenv('X')\n",
    })

    result = ConfinedImport(
        names=("os",), attrs=("os.getenv",),
        allow_paths=("pkg/pure/**",), attr_allow_paths=(),
    ).check(ws)

    assert result.state is State.FAIL
    assert result.examined_n == 1
    assert [f.anchor for f in result.findings] == ["os.getenv"]


def confined_import_should_inherit_allow_paths_for_attrs_when_attr_allow_paths_is_none():
    ws = FakeWorkspace(files={
        "pkg/pure/run.py": "import os\nos.getenv('X')\n",
        "app.py": "x = 1\n",
    })

    result = ConfinedImport(
        names=("os",), attrs=("os.getenv",), allow_paths=("pkg/pure/**",),
    ).check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


def confined_import_should_keep_import_bans_when_only_attr_allow_paths_matches():
    ws = FakeWorkspace(files={
        "pkg/pure/run.py": "import os\n",
    })

    result = ConfinedImport(
        names=("os",), allow_paths=(), attr_allow_paths=("pkg/pure/**",),
    ).check(ws)

    assert result.state is State.FAIL
    assert [f.anchor for f in result.findings] == ["os"]


def confined_import_should_bite_its_attr_plants_when_only_attrs_are_configured(tmp_path):
    check = ConfinedImport(attrs=("os.getenv",))

    assert_bites(check, tmp_path)

    assert check.id


def confined_import_should_fail_when_an_aliased_module_calls_a_dotted_attr():
    ws = FakeWorkspace(files={
        "app.py": "import os as o\no.path.realpath('x')\n",
    })

    result = ConfinedImport(attrs=("os.path.realpath",)).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "os.path.realpath"
    assert result.findings[0].line == 2


def confined_import_should_fail_when_os_path_import_calls_os_getenv():
    ws = FakeWorkspace(files={
        "app.py": "import os.path\nos.getenv('X')\n",
    })

    result = ConfinedImport(attrs=("os.getenv",)).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "os.getenv"


def confined_import_should_fail_when_builtin_open_is_called():
    ws = FakeWorkspace(files={"app.py": "open('x')\n"})

    result = ConfinedImport(attrs=("builtins.open",)).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "builtins.open"


def confined_import_should_pass_when_open_is_shadowed_by_a_local_binding():
    ws = FakeWorkspace(files={
        "app.py": "open = lambda *a: None\nopen('x')\n",
    })

    result = ConfinedImport(attrs=("builtins.open",)).check(ws)

    assert result.state is State.PASS


def confined_import_should_fail_when_a_reference_reads_a_banned_attribute():
    ws = FakeWorkspace(files={
        "app.py": "import os\nvalue = os.environ['X']\n",
    })

    result = ConfinedImport(
        attrs=("os.environ",), match="reference",
    ).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "os.environ"
    assert result.findings[0].line == 2


def confined_import_should_fail_when_a_reference_passes_a_banned_callable():
    ws = FakeWorkspace(files={
        "app.py": "import os\nhandler = os.path.exists\n",
    })

    result = ConfinedImport(
        attrs=("os.path.exists",), match="reference",
    ).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "os.path.exists"


def confined_import_should_pass_when_a_call_is_outside_the_configured_paths():
    ws = FakeWorkspace(files={
        "src/pure/run.py": "import os\nos.getenv('X')\n",
        "app.py": "import os\nos.getenv('X')\n",
    })

    result = ConfinedImport(
        attrs=("os.getenv",), paths=("src/pure/**",),
    ).check(ws)

    assert result.state is State.FAIL
    assert [f.path for f in result.findings] == ["src/pure/run.py"]
    assert result.examined_n == 1


def confined_import_should_select_nothing_when_paths_is_empty():
    ws = FakeWorkspace(files={"app.py": "import asyncio\n"})

    result = ConfinedImport(names=("asyncio",), paths=()).check(ws)

    assert result.state is State.VACUOUS
    assert result.examined_n == 0


def confined_import_should_count_only_actively_scanned_files_when_paths_selects_a_subset():
    ws = FakeWorkspace(files={
        "pkg/pure/run.py": "import os\nos.getenv('X')\n",
        "app.py": "import os\nos.getenv('X')\n",
    })

    result = ConfinedImport(
        names=("os",), attrs=("os.getenv",),
        allow_paths=("pkg/pure/**",), attr_allow_paths=(),
        paths=("pkg/pure/**",),
    ).check(ws)

    assert result.findings[0].anchor == "os.getenv"
    assert result.examined_n == 1


def confined_import_should_fail_when_a_class_body_uses_an_imported_attr():
    ws = FakeWorkspace(files={
        "app.py": (
            "class C:\n"
            "    import os\n"
            "    value = os.getenv('X')\n"
        ),
    })

    result = ConfinedImport(attrs=("os.getenv",)).check(ws)

    assert result.state is State.FAIL


def confined_import_should_fail_when_a_bare_global_precedes_an_imported_attr():
    ws = FakeWorkspace(files={
        "app.py": (
            "import os\n"
            "def f():\n"
            "    global os\n"
            "    return os.getenv('X')\n"
        ),
    })

    result = ConfinedImport(attrs=("os.getenv",)).check(ws)

    assert result.state is State.FAIL


def confined_import_should_fail_when_a_lambda_default_uses_an_imported_attr():
    ws = FakeWorkspace(files={
        "app.py": (
            "import os\n"
            "f = lambda x=os.getenv('X'): x\n"
        ),
    })

    result = ConfinedImport(attrs=("os.getenv",)).check(ws)

    assert result.state is State.FAIL


def confined_import_should_fail_when_a_comprehension_target_is_local_to_the_comprehension():
    ws = FakeWorkspace(files={
        "app.py": (
            "import os\n"
            "names = [os for os in ['a']]\n"
            "value = os.getenv('X')\n"
        ),
    })

    result = ConfinedImport(attrs=("os.getenv",)).check(ws)

    assert result.state is State.FAIL
