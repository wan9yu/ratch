"""Behavior specs for RunReport, derive_state, and Runner."""
from unittest import mock

from ratch.result import Finding, Result, State, verdict
from ratch.runner import Runner, _worker_count, derive_state
from ratch.testing import FakeWorkspace, make_tmp_repo
from ratch.workspace import Workspace


def derive_state_should_be_fail_when_findings_present_below_min_surface():
    finding = Finding(rule_id="r", path="p", anchor="a")

    actual_state = derive_state(State.PASS, examined_n=0, unparseable_n=0,
                                tolerates_unparseable=True, findings=[finding],
                                min_surface=5)

    assert actual_state is State.FAIL


def derive_state_should_be_vacuous_when_below_min_surface_and_no_findings():
    actual_state = derive_state(State.PASS, examined_n=1, unparseable_n=0,
                                tolerates_unparseable=True, findings=[],
                                min_surface=5)

    expected_state = State.VACUOUS

    assert actual_state is expected_state


def derive_state_should_pass_not_applicable_through_when_a_check_reports_it():
    actual_state = derive_state(State.NOT_APPLICABLE, examined_n=0,
                                unparseable_n=0, tolerates_unparseable=False,
                                findings=[], min_surface=1)

    expected_state = State.NOT_APPLICABLE

    assert actual_state is expected_state


def derive_state_should_be_fail_when_a_selected_file_is_unparseable():
    actual_state = derive_state(State.PASS, examined_n=1, unparseable_n=1,
                                tolerates_unparseable=False, findings=[],
                                min_surface=1)

    expected_state = State.FAIL

    assert actual_state is expected_state


class _StubCheck:
    tolerates_unparseable = True

    def __init__(self, id, kind, result):
        self.id = id
        self.kind = kind
        self._result = result

    def check(self, ws):
        return self._result


class _RaisingCheck:
    id = "boom"
    kind = "check"
    tolerates_unparseable = True

    def check(self, ws):
        raise RuntimeError("boom")


class _AstCheck:
    kind = "check"
    tolerates_unparseable = False
    min_surface = 1

    def __init__(self, check_id):
        self.id = check_id

    def check(self, ws):
        tree = ws.ast("broken.py")
        return Result(
            check_id=self.id, state=State.PASS,
            examined_n=1 if tree is not None else 0,
            unparseable_n=ws.unparseable_n,
        )


class _ThinCheck:
    id = "thin"
    kind = "check"
    tolerates_unparseable = True
    min_surface = 2

    def check(self, ws):
        return Result(check_id="thin", state=State.PASS, examined_n=1)


def runner_should_exit_three_when_gate_check_returns_warn():
    gate = _StubCheck(id="warn-gate", kind="gate",
                       result=Result(check_id="warn-gate", state=State.WARN,
                                     examined_n=3))

    report = Runner().run([gate], FakeWorkspace({}))

    assert report.exit_code == 3


def runner_should_exit_one_when_fail_outranks_vacuous():
    failing = _StubCheck(id="fails", kind="check",
                          result=Result(check_id="fails", state=State.FAIL,
                                        examined_n=9,
                                        findings=[Finding("fails", "p", "a")]))
    thin = _StubCheck(id="thin", kind="check",
                       result=Result(check_id="thin", state=State.PASS,
                                     examined_n=0))

    report = Runner().run([failing, thin], FakeWorkspace({}))

    assert report.exit_code == 1


def runner_should_exit_three_when_non_gate_check_returns_warn():
    # WARN has no EXIT/PRECEDENCE entry of its own; a plain (non-gate)
    # check returning WARN must still be coerced to ERROR, not ignored.
    warn_check = _StubCheck(id="warn-plain", kind="check",
                             result=Result(check_id="warn-plain", state=State.WARN,
                                           examined_n=3))

    report = Runner(use_nice=False).run([warn_check], FakeWorkspace({}))

    assert report.exit_code == 3


def runner_should_mark_error_and_keep_running_other_checks_when_a_check_raises():
    raising = _RaisingCheck()
    ok = _StubCheck(id="ok", kind="check",
                     result=Result(check_id="ok", state=State.PASS, examined_n=3))

    report = Runner(use_nice=False).run([raising, ok], FakeWorkspace({}))

    assert report.results["boom"].state is State.ERROR
    assert report.results["boom"].diagnostic == "RuntimeError: boom"
    assert report.results["ok"].state is State.PASS
    assert report.exit_code == 3


def runner_should_explain_vacuous_when_examined_is_below_min_surface():
    report = Runner(use_nice=False).run([_ThinCheck()], FakeWorkspace({}))

    result = report.results["thin"]

    assert result.state is State.VACUOUS
    assert result.diagnostic == "examined 1 < min_surface 2"


def runner_should_attach_an_unparseable_finding_when_a_selected_file_has_a_syntax_error():
    ws = FakeWorkspace(files={"broken.py": "def (:\n"})

    report = Runner(use_nice=False).run([_AstCheck("ast")], ws)

    result = report.results["ast"]
    assert result.state is State.FAIL
    assert [f.identity for f in result.findings] == [
        ("ast", "broken.py", "unparseable"),
    ]


def runner_should_count_a_parse_failure_per_check_when_two_checks_read_one_broken_file(tmp_path):
    repo = make_tmp_repo(tmp_path, {"broken.py": "def (:\n"})
    ws = Workspace(repo, "worktree")

    report = Runner(use_nice=False).run(
        [_AstCheck("first"), _AstCheck("second")], ws,
    )

    assert report.results["first"].unparseable_n == 1
    assert report.results["second"].unparseable_n == 1
    assert report.results["second"].state is State.FAIL


def runner_should_size_workers_to_the_value_when_jobs_is_an_int():
    actual_workers = _worker_count(3)

    expected_workers = 3

    assert actual_workers == expected_workers


def runner_should_size_workers_to_cpu_minus_two_when_jobs_is_auto():
    with mock.patch("ratch.runner.os.cpu_count", return_value=8):
        actual_workers = _worker_count("auto")

    expected_workers = 6

    assert actual_workers == expected_workers


def runner_should_round_a_float_jobs_setting_when_cpu_count_is_even():
    with mock.patch("ratch.runner.os.cpu_count", return_value=8):
        actual_workers = _worker_count(0.5)

    expected_workers = 4

    assert actual_workers == expected_workers


def runner_should_floor_workers_at_one_when_the_machine_has_one_cpu():
    with mock.patch("ratch.runner.os.cpu_count", return_value=1):
        actual_fraction = _worker_count(0.5)
        actual_auto = _worker_count("auto")

    expected_workers = 1

    assert actual_fraction == expected_workers
    assert actual_auto == expected_workers


def runner_should_floor_explicit_jobs_at_one_when_jobs_is_not_positive():
    actual_zero = _worker_count(0)
    actual_negative = _worker_count(-3)

    expected_workers = 1

    assert actual_zero == expected_workers
    assert actual_negative == expected_workers


class _MinimalCheck:
    id = "minimal"

    def check(self, ws):
        ws.ast("a.py")
        return Result(
            check_id="minimal", state=State.PASS, examined_n=1,
            unparseable_n=ws.unparseable_n,
        )

    def plants(self, ws):
        return ()

    def fixture(self, kit):
        return FakeWorkspace(files={})


def runner_should_pass_a_minimal_check_when_tolerates_unparseable_is_omitted():
    ws = FakeWorkspace(files={"a.py": "x = 1\n"})

    report = Runner(use_nice=False).run([_MinimalCheck()], ws)

    assert report.results["minimal"].state is State.PASS


def runner_should_fail_a_minimal_check_when_a_selected_file_is_unparseable():
    ws = FakeWorkspace(files={"a.py": "def broken(:\n"})

    report = Runner(use_nice=False).run([_MinimalCheck()], ws)

    assert report.results["minimal"].state is State.FAIL


def verdict_should_fail_when_findings_are_present_even_below_min_surface():
    finding = Finding(rule_id="r", path="p", anchor="a")
    examined_n = 0
    min_surface = 5

    actual = verdict([finding], examined_n, min_surface)

    assert actual is State.FAIL


def verdict_should_be_vacuous_when_below_min_surface_without_findings():
    findings = []
    examined_n = 0
    min_surface = 1

    actual = verdict(findings, examined_n, min_surface)

    assert actual is State.VACUOUS


def verdict_should_be_not_applicable_when_not_applicable_is_true_below_min_surface():
    findings = []
    examined_n = 0
    min_surface = 1

    actual = verdict(findings, examined_n, min_surface, not_applicable=True)

    assert actual is State.NOT_APPLICABLE


def verdict_should_pass_when_examined_meets_min_surface():
    findings = []
    examined_n = 2
    min_surface = 1

    actual = verdict(findings, examined_n, min_surface)

    assert actual is State.PASS


def runner_should_carry_kind_and_labels_when_entries_are_built():
    class Eye:
        id = "eye"
        kind = "eye"
        def check(self, ws):
            return Result("eye", State.PASS, examined_n=1)
    class Gate:
        id = "gate"
        kind = "gate"
        def check(self, ws):
            return Result("gate", State.PASS, examined_n=1)
    ws = FakeWorkspace(files={})

    report = Runner(use_nice=False).run([Gate(), Eye()], ws)
    actual = [(e.label, e.check_id, e.kind) for e in report.entries]

    assert actual == [
        ("gate", "gate", "gate"),
        ("eye", "eye", "eye"),
    ]


def runner_should_number_duplicate_labels_when_two_checks_share_an_id():
    class Dup:
        id = "dup"
        def __init__(self, value):
            self.value = value
        def check(self, ws):
            return Result("dup", State.PASS, examined_n=self.value)
    ws = FakeWorkspace(files={})

    report = Runner(use_nice=False).run([Dup(1), Dup(2)], ws)

    assert [e.label for e in report.entries] == ["dup#1", "dup#2"]
    assert report.results["dup"].examined_n == 2


def runner_should_fail_a_not_applicable_result_when_a_python_file_is_unparseable():
    from ratch.checks.injected_clock import InjectedClock
    from ratch.testing import FakeWorkspace
    ws = FakeWorkspace(files={
        "app.py": "x = 1\n",
        "broken.py": "def broken(:\n",
    })

    report = Runner(use_nice=False).run([InjectedClock()], ws)

    assert report.results["injected-clock"].state is State.FAIL
    assert report.exit_code == 1
