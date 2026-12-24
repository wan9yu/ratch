import importlib

import pytest

from ratch.registry import discover
from ratch.result import State
from ratch.runner import Runner
from ratch.testing import FakeWorkspace, assert_bites

InjectedClock = importlib.import_module(
    "ratch.checks.injected_clock"
).InjectedClock


def injected_clock_should_be_not_applicable_when_no_clock_type_exists():
    ws = FakeWorkspace(files={'app.py': 'import time\nnow = time.time()\n'})

    actual_state = InjectedClock().check(ws).state

    expected_state = State.NOT_APPLICABLE
    assert actual_state is expected_state


def injected_clock_should_fail_when_unarmed_tree_has_unparseable_py():
    ws = FakeWorkspace(files={
        "app.py": "value = 1\n",
        "broken.py": "def broken(:\n",
    })

    report = Runner(use_nice=False).run([InjectedClock()], ws)

    actual_state = report.results["injected-clock"].state
    assert actual_state is State.FAIL
    assert report.exit_code == 1


def injected_clock_should_be_vacuous_when_required_seam_is_absent():
    ws = FakeWorkspace(files={"app.py": "import time\nnow = time.time()\n"})

    report = Runner(use_nice=False).run(
        [InjectedClock(require_armed=True)], ws,
    )

    actual_state = report.results["injected-clock"].state
    assert actual_state is State.VACUOUS
    assert report.results["injected-clock"].examined_n == 0
    assert report.exit_code == 2


def injected_clock_should_fail_when_required_seam_is_absent_and_tree_has_unparseable_py():
    ws = FakeWorkspace(files={
        "app.py": "value = 1\n",
        "broken.py": "def broken(:\n",
    })

    report = Runner(use_nice=False).run(
        [InjectedClock(require_armed=True)], ws,
    )

    assert report.results["injected-clock"].state is State.FAIL
    assert report.exit_code == 1


def injected_clock_should_be_not_applicable_when_seam_is_absent_and_not_required():
    ws = FakeWorkspace(files={"app.py": "import time\nnow = time.time()\n"})

    result = InjectedClock(require_armed=False).check(ws)
    report = Runner(use_nice=False).run(
        [InjectedClock(require_armed=False)], ws,
    )

    assert result.state is State.NOT_APPLICABLE
    assert result.examined_n == 0
    assert report.exit_code == 0


def injected_clock_should_fail_when_a_clock_exists_and_time_is_raw():
    ws = FakeWorkspace(files={'clock.py': 'class Clock:\n    pass\n', 'app.py': 'import time\nnow = time.time()\n'})

    actual_state = InjectedClock().check(ws).state

    expected_state = State.FAIL
    assert actual_state is expected_state


def _armed(app):
    return FakeWorkspace(files={
        "clock.py": "class Clock:\n    pass\n",
        "app.py": app,
    })


def injected_clock_should_pass_when_injected_clock_sleep_is_called():
    ws = FakeWorkspace(files={
        "clock.py": "class Clock:\n    def sleep(self, n):\n        pass\n",
        "app.py": "def run(clock):\n    clock.sleep(1)\n",
    })

    result = InjectedClock().check(ws)

    assert result.state is State.PASS


def injected_clock_should_fail_when_sleep_is_imported_from_time():
    ws = _armed("from time import sleep\nsleep(1)\n")

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL


def injected_clock_should_report_the_first_leak_when_calls_are_out_of_source_order():
    ws = _armed(
        "import time\n"
        "def read():\n"
        "    return time.time()\n"
        "time.sleep(1)\n"
    )

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL
    first = result.findings[0]
    assert first.line == 3
    assert "sleep" not in first.anchor


def injected_clock_should_fail_when_datetime_now_is_imported_from_datetime():
    ws = _armed("from datetime import datetime\ndatetime.now()\n")

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL


def injected_clock_should_fail_when_datetime_datetime_now_is_called():
    ws = _armed("import datetime\ndatetime.datetime.now()\n")

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL


def injected_clock_should_pass_when_system_clock_monotonic_is_called():
    ws = _armed("SYSTEM_CLOCK.monotonic()\n")

    result = InjectedClock().check(ws)

    assert result.state is State.PASS


def injected_clock_should_fail_when_time_is_imported_under_an_alias():
    ws = _armed("import time as t\nt.time()\n")

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL


def injected_clock_should_fail_when_extra_time_attr_is_arrow_now():
    ws = _armed("import arrow\nstamp = arrow.now()\n")
    plain = _armed("import arrow\nstamp = arrow.now()\n")

    result = InjectedClock(extra_time_attrs=("arrow.now",)).check(ws)
    quiet = InjectedClock().check(plain)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "arrow.now"
    assert quiet.state is State.PASS


def injected_clock_should_fail_when_date_today_is_imported_from_datetime():
    ws = _armed("from datetime import date\ndate.today()\n")

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL


def injected_clock_should_pass_when_strftime_is_called_on_a_datetime():
    ws = _armed("stamp.strftime('%Y')\n")

    result = InjectedClock(extra_time_attrs=("strftime",)).check(ws)

    assert result.state is State.PASS


def injected_clock_should_fail_when_localtime_is_called_without_arguments():
    ws = _armed("import time\nstamp = time.localtime()\n")

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "time.localtime"


def injected_clock_should_pass_when_localtime_converts_a_supplied_timestamp():
    ws = _armed("import time\nstamp = time.localtime(0)\n")

    result = InjectedClock().check(ws)

    assert result.state is State.PASS
    assert result.findings == []


def injected_clock_should_fail_when_strftime_formats_the_current_time():
    ws = _armed('import time\nstamp = time.strftime("%Y")\n')

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "time.strftime"


def injected_clock_should_pass_when_strftime_formats_a_supplied_time():
    ws = _armed('import time\nstamp = time.strftime("%Y", time.gmtime(0))\n')

    result = InjectedClock().check(ws)

    assert result.state is State.PASS
    assert result.findings == []


def injected_clock_should_pass_when_sleep_is_zero():
    ws = _armed(
        "import asyncio\n"
        "import time\n"
        "time.sleep(0)\n"
        "time.sleep(+0)\n"
        "time.sleep(seconds=0)\n"
        "time.sleep(-0.0)\n"
        "async def wait():\n"
        "    await asyncio.sleep(0.0)\n"
        "    await asyncio.sleep(delay=0)\n"
        "    await asyncio.sleep(seconds=0)\n"
    )

    result = InjectedClock().check(ws)

    assert result.state is State.PASS
    assert result.findings == []


def injected_clock_should_fail_when_extra_time_attr_keeps_the_default_reads():
    ws = _armed("import time\nnow = time.time()\n")

    result = InjectedClock(extra_time_attrs=("run",)).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "time.time"


def injected_clock_should_bite_its_plants_when_checked_against_its_own_fixture(tmp_path):
    check = InjectedClock()

    assert_bites(check, tmp_path)

    assert check.id


def injected_clock_should_be_discoverable_when_registered_as_an_entry_point():
    catalog = discover()

    loaded = catalog.get("injected-clock")

    assert loaded is InjectedClock


def injected_clock_should_be_not_applicable_when_clock_paths_file_is_absent():
    ws = FakeWorkspace(files={"app.py": "import time\nnow = time.time()\n"})

    result = InjectedClock(clock_paths=("pkg/clock.py",)).check(ws)

    assert result.state is State.NOT_APPLICABLE


def injected_clock_should_fail_when_clock_paths_exists_and_app_reads_time():
    ws = FakeWorkspace(files={
        "pkg/clock.py": "class Clock:\n    pass\n",
        "pkg/app.py": "import time\nnow = time.time()\n",
    })

    result = InjectedClock(
        clock_paths=("pkg/clock.py",), paths=("pkg/**/*.py",),
    ).check(ws)

    assert result.state is State.FAIL


def injected_clock_should_fail_when_clock_paths_omits_the_directory_prefix():
    ws = FakeWorkspace(files={
        "pkg/clock.py": "class Clock:\n    pass\n",
        "pkg/app.py": "import time\nnow = time.time()\n",
    })

    result = InjectedClock(clock_paths=("clock.py",)).check(ws)

    assert result.state is State.FAIL
    assert result.examined_n == 1


def injected_clock_should_fail_when_clock_paths_arms_without_a_clock_type():
    ws = FakeWorkspace(files={
        "pkg/clock.py": "value = 1\n",
        "pkg/app.py": "import time\nnow = time.time()\n",
    })

    result = InjectedClock(clock_paths=("pkg/clock.py",)).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "time.time"


def injected_clock_should_pass_when_paths_excludes_the_reading_module():
    ws = FakeWorkspace(files={
        "pkg/clock.py": "value = 1\n",
        "pkg/app.py": "value = 1\n",
        "other/leak.py": "import time\nnow = time.time()\n",
    })

    result = InjectedClock(
        clock_paths=("pkg/clock.py",), paths=("pkg/**/*.py",),
    ).check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


@pytest.mark.parametrize(
    ("source", "anchor"),
    [
        ("import time\nnow = time.time()\n", "time.time"),
        ("import time\nnow = time.time_ns()\n", "time.time_ns"),
        ("import time\nnow = time.monotonic()\n", "time.monotonic"),
        ("import time\nnow = time.monotonic_ns()\n", "time.monotonic_ns"),
        ("import time\nnow = time.perf_counter()\n", "time.perf_counter"),
        ("import time\nnow = time.perf_counter_ns()\n", "time.perf_counter_ns"),
        ("import time\nnow = time.process_time()\n", "time.process_time"),
        ("import time\nnow = time.process_time_ns()\n", "time.process_time_ns"),
        ("import time\nnow = time.thread_time()\n", "time.thread_time"),
        ("import time\nnow = time.thread_time_ns()\n", "time.thread_time_ns"),
        ("import time\nnow = time.clock_gettime(0)\n", "time.clock_gettime"),
        ("import time\nnow = time.clock_gettime_ns(0)\n",
         "time.clock_gettime_ns"),
        ("import time\ntime.sleep(1)\n", "time.sleep"),
        ("import time\ntime.sleep(False)\n", "time.sleep"),
        ("import time\ntime.sleep(0j)\n", "time.sleep"),
        ("import time\ntime.sleep(0, 1)\n", "time.sleep"),
        ("import time\ntime.sleep(**opts)\n", "time.sleep"),
        ("import time\nstamp = time.ctime()\n", "time.ctime"),
        ("import time\nstamp = time.gmtime()\n", "time.gmtime"),
        ("import time\nstamp = time.asctime()\n", "time.asctime"),
        ("from time import strftime\nstamp = strftime('%Y')\n",
         "time.strftime"),
        ("import time as t\nnow = t.time()\n", "time.time"),
        ("from time import sleep\nsleep(1)\n", "time.sleep"),
        (
            "import asyncio\n"
            "async def wait():\n"
            "    await asyncio.sleep(1)\n",
            "asyncio.sleep",
        ),
        (
            "import asyncio as aio\n"
            "async def wait():\n"
            "    await aio.sleep(1)\n",
            "asyncio.sleep",
        ),
        (
            "from asyncio import sleep\n"
            "async def wait():\n"
            "    await sleep(1)\n",
            "asyncio.sleep",
        ),
        ("from datetime import datetime\nnow = datetime.now()\n",
         "datetime.now"),
        ("from datetime import date\ntoday = date.today()\n",
         "datetime.today"),
        ("import datetime\nnow = datetime.datetime.now()\n", "datetime.now"),
        ("import datetime\nnow = datetime.datetime.utcnow()\n",
         "datetime.utcnow"),
        ("import datetime as dt\nnow = dt.datetime.now()\n", "datetime.now"),
    ],
)
def injected_clock_should_report_the_qualified_anchor_when_a_default_read_is_called(
    source, anchor
):
    ws = _armed(source)

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL
    assert anchor in {finding.anchor for finding in result.findings}


@pytest.mark.parametrize(
    "source",
    [
        "import asyncio\nasyncio.run(main())\n",
        "from datetime import timezone\nstamp = timezone.now()\n",
        "import arrow\nstamp = arrow.datetime.now()\n",
        "import asyncio.tasks as tasks\ntasks.sleep(1)\n",
        "from .time import sleep\nsleep(1)\n",
        "def run(clock):\n    clock.sleep(1)\n",
        "SYSTEM_CLOCK.monotonic()\n",
        "import time\nstamp = time.ctime(0)\n",
        "import time\nstamp = time.gmtime(stamp)\n",
        "import time\nstamp = time.asctime(stamp)\n",
        "import time\nstamp = time.ctime(secs=0)\n",
        'import time\nstamp = time.strftime(fmt="%Y")\n',
        "import time\nstamp = time.strftime(*formats)\n",
    ],
)
def injected_clock_should_pass_when_the_call_target_is_not_a_default_read(source):
    ws = _armed(source)

    result = InjectedClock().check(ws)

    assert result.state is State.PASS


@pytest.mark.parametrize(
    "source",
    [
        'import numpy as np\nstamp = np.datetime64("now")\n',
        "import pandas as pd\nstamp = pd.Timestamp.now()\n",
        "import asyncio\nloop = asyncio.new_event_loop()\nloop.time()\n",
        'import time\nread = getattr(time, "time")\nnow = read()\n',
        'now = __import__("time").time()\n',
        "import datetime\nday = datetime.date(2020, 1, 1)\nday.today()\n",
        "import datetime\nstamp = datetime.timedelta(0)\n",
        "import asyncio.tasks\nasyncio.tasks.sleep(1)\n",
        "from time import *\nnow = monotonic()\n",
        "from time import time\nread = time\n",
        "import time\ntime.clock_settime(0, 0)\n",
        "import time\nstamp = time.mktime(tuple())\n",
    ],
)
def injected_clock_should_pass_when_the_escape_form_stays_out_of_scope(source):
    ws = _armed(source)

    result = InjectedClock().check(ws)

    assert result.state is State.PASS


def injected_clock_should_fail_when_an_unaliased_dotted_import_binds_its_first_segment():
    ws = _armed("import asyncio.tasks\nasyncio.sleep(1)\n")

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "asyncio.sleep"


def injected_clock_should_be_not_applicable_when_clock_paths_disables_the_class_scan():
    ws = FakeWorkspace(files={
        "other/seam.py": "class Clock:\n    pass\n",
        "app.py": "import time\nnow = time.time()\n",
    })

    result = InjectedClock(clock_paths=("pkg/clock.py",)).check(ws)

    assert result.state is State.NOT_APPLICABLE


def injected_clock_should_pass_when_a_configured_clock_path_exempts_the_seam_file():
    ws = FakeWorkspace(files={
        "seam.py": (
            "import time\n"
            "class Clock:\n"
            "    pass\n"
            "time.sleep(1)\n"
        ),
        "app.py": "value = 1\n",
    })

    result = InjectedClock(clock_path="seam.py").check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


def injected_clock_should_pass_when_the_clock_path_suffix_exempts_the_seam_file():
    ws = FakeWorkspace(files={
        "svc/clock.py": (
            "import time\n"
            "class Clock:\n"
            "    pass\n"
            "time.sleep(1)\n"
        ),
        "svc/app.py": "value = 1\n",
    })

    result = InjectedClock().check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


def injected_clock_should_report_every_hit_when_a_file_reads_several_clocks():
    ws = _armed(
        "import asyncio\n"
        "import time\n"
        "now = time.time()\n"
        "stamp = time.monotonic_ns()\n"
        "async def wait():\n"
        "    await asyncio.sleep(1)\n"
    )

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL
    assert [finding.anchor for finding in result.findings] == [
        "time.time", "time.monotonic_ns", "asyncio.sleep",
    ]
    assert [finding.line for finding in result.findings] == [3, 4, 6]


def injected_clock_should_fail_when_clock_is_assigned_to_a_name():
    ws = _armed("import time\nread = time.monotonic\n")

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "time.monotonic"


def injected_clock_should_fail_when_clock_is_a_default_argument():
    ws = _armed(
        "import time\n"
        "def stamp(at=time.time):\n"
        "    return at\n"
    )

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "time.time"


def injected_clock_should_fail_when_a_gated_clock_is_captured_without_a_call():
    ws = _armed("import time\nconvert = time.localtime\n")

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "time.localtime"


@pytest.mark.parametrize(
    ("source", "anchor"),
    [
        ("import time\nfn = time.strftime\n", "time.strftime"),
        ("import time\nfn = time.ctime\n", "time.ctime"),
        ("import time\nfn = time.gmtime\n", "time.gmtime"),
        ("import time\nfn = time.asctime\n", "time.asctime"),
    ],
)
def injected_clock_should_fail_when_a_gated_read_is_captured_without_a_call(
    source, anchor
):
    ws = _armed(source)

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == anchor


def injected_clock_should_pass_when_a_clock_attribute_is_reassigned():
    ws = _armed("import time\ntime.time = fake\n")

    result = InjectedClock().check(ws)

    assert result.state is State.PASS
    assert result.findings == []


def injected_clock_should_report_one_finding_when_a_clock_is_both_called_and_captured():
    ws = _armed("import time\nnow = time.time()\nfn = time.time\n")

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL
    assert [finding.line for finding in result.findings] == [2, 3]
    assert sum(1 for finding in result.findings if finding.line == 2) == 1


def injected_clock_should_fail_when_a_guarded_shadow_follows_a_real_import():
    ws = _armed(
        "import time\n"
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n"
        "    import arrow as time\n"
        "now = time.time()\n"
    )

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "time.time"


def injected_clock_should_pass_when_a_guarded_import_is_the_only_binding():
    ws = _armed(
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n"
        "    import asyncio\n"
        "asyncio.sleep(1)\n"
    )

    result = InjectedClock().check(ws)

    assert result.state is State.PASS


def injected_clock_should_fail_when_a_type_checking_guard_has_an_else_import():
    ws = _armed(
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n"
        "    import arrow as time\n"
        "else:\n"
        "    import time\n"
        "now = time.time()\n"
    )

    result = InjectedClock().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "time.time"


def injected_clock_should_pass_when_a_dotless_extra_spec_reaches_only_the_time_module():
    ws = _armed("import asyncio\nasyncio.run(main())\n")

    result = InjectedClock(extra_time_attrs=("run",)).check(ws)

    assert result.state is State.PASS


def injected_clock_should_fail_when_a_dotless_extra_spec_matches_a_time_call():
    ws = _armed("import time\ntime.run()\n")

    result = InjectedClock(extra_time_attrs=("run",)).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "time.run"


def injected_clock_should_fail_when_an_extra_spec_names_the_receiver_module():
    ws = _armed("import asyncio\nasyncio.run(main())\n")

    result = InjectedClock(extra_time_attrs=("asyncio.run",)).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "asyncio.run"


def injected_clock_should_fail_when_a_dotted_extra_spec_keeps_the_whole_module_path():
    ws = _armed('import os.path as path\nstamp = path.getmtime("f")\n')

    result = InjectedClock(
        extra_time_attrs=("os.path.getmtime",),
    ).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "os.path.getmtime"


def injected_clock_should_be_vacuous_when_examined_modules_stay_below_min_surface():
    ws = FakeWorkspace(files={
        "clock.py": "class Clock:\n    pass\n",
        "app.py": "value = 1\n",
    })

    result = InjectedClock(min_surface=2).check(ws)

    assert result.state is State.VACUOUS
    assert result.examined_n == 1


def injected_clock_should_fail_when_a_dotless_dt_extra_spec_matches_a_datetime_call():
    ws = _armed("import datetime\nnow = datetime.datetime.fromtimestamp(0)\n")

    result = InjectedClock(extra_dt_attrs=("fromtimestamp",)).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "datetime.fromtimestamp"


def injected_clock_should_pass_when_a_file_stays_within_its_budget():
    ws = _armed(
        "import time\nnow = time.time()\nstamp = time.monotonic_ns()\n",
    )

    result = InjectedClock(budgets={"app.py": 2}).check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


def injected_clock_should_fail_when_a_file_exceeds_its_budget():
    ws = _armed(
        "import time\n"
        "now = time.time()\n"
        "stamp = time.monotonic_ns()\n"
        "tick = time.perf_counter()\n"
    )

    result = InjectedClock(budgets={"app.py": 2}).check(ws)

    assert result.state is State.FAIL
    assert [f.anchor for f in result.findings] == ["over-budget"]
    assert result.findings[0].count == 3


def injected_clock_should_fail_when_a_budget_is_stale_because_the_file_has_no_reads():
    ws = _armed("value = 1\n")

    result = InjectedClock(budgets={"app.py": 2}).check(ws)

    assert result.state is State.FAIL
    assert [f.anchor for f in result.findings] == ["stale"]


def injected_clock_should_fail_when_a_file_has_fewer_reads_than_its_budget():
    ws = _armed("import time\nnow = time.time()\n")

    result = InjectedClock(budgets={"app.py": 2}).check(ws)

    assert result.state is State.FAIL
    assert [f.anchor for f in result.findings] == ["stale"]


def injected_clock_should_fail_when_a_budget_names_an_unexamined_path():
    ws = _armed("value = 1\n")

    result = InjectedClock(budgets={"other.py": 2}).check(ws)

    assert result.state is State.FAIL
    assert [f.anchor for f in result.findings] == ["missing"]


def injected_clock_should_raise_when_a_budget_is_not_positive():
    invalid_budget = {"app.py": 0}

    with pytest.raises(ValueError) as raised:
        InjectedClock(budgets=invalid_budget)

    assert "budgets" in str(raised.value)


def injected_clock_should_report_not_applicable_and_measured_when_no_clock_seam_exists():
    ws = FakeWorkspace(files={"app.py": "import time\nnow = time.time()\n"})

    result = InjectedClock().check(ws)

    assert result.state is State.NOT_APPLICABLE
    assert result.examined_n == 0
    assert result.measured is not None
    assert "unarmed" in str(result.measured.value)


def injected_clock_should_be_vacuous_and_still_measured_when_armed_required_without_clock():
    ws = FakeWorkspace(files={"app.py": "value = 1\n"})

    result = InjectedClock(require_armed=True).check(ws)

    assert result.state is State.VACUOUS
    assert result.measured is not None
    assert "unarmed" in str(result.measured.value)


def injected_clock_should_fail_when_budgets_are_configured_without_an_armed_seam():
    ws = FakeWorkspace(files={"app.py": "import time\nnow = time.time()\n"})

    result = InjectedClock(budgets={"app.py": 1}).check(ws)

    assert result.state is State.FAIL
    assert result.measured is not None
    assert "unarmed" in str(result.measured.value)


def injected_clock_should_expose_budget_entries_when_budgets_are_configured():
    budgets = {"bravo.py": 2, "alpha.py": 3}

    check = InjectedClock(budgets=budgets)

    assert list(check.exemptions()) == [
        ("budget", "alpha.py", 3),
        ("budget", "bravo.py", 2),
    ]
