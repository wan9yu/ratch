import importlib

import pytest

from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites

BddTestConventions = importlib.import_module(
    "ratch.checks.bdd_conventions"
).BddTestConventions

_GWT = (
    "def foo_should_bar_when_baz():\n"
    "    x = 1\n"
    "\n"
    "    y = 2\n"
    "\n"
    "    assert x\n"
)


def bdd_test_conventions_should_fail_when_a_test_uses_the_test_prefix():
    ws = FakeWorkspace(files={"tests/t.py": "def test_foo():\n    pass\n"})

    result = BddTestConventions().check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("bdd-test-conventions", "tests/t.py", "test_foo")
        for f in result.findings
    )


def bdd_test_conventions_should_fail_when_a_name_has_a_disjunction_segment():
    ws = FakeWorkspace(
        files={"tests/t.py": "def foo_should_pass_or_fail_when_x():\n    pass\n"}
    )

    result = BddTestConventions().check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == (
            "bdd-test-conventions",
            "tests/t.py",
            "foo_should_pass_or_fail_when_x",
        )
        for f in result.findings
    )


def bdd_test_conventions_should_fail_when_a_name_lacks_when():
    ws = FakeWorkspace(files={"tests/t.py": "def foo_should_bar():\n    pass\n"})

    result = BddTestConventions().check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("bdd-test-conventions", "tests/t.py", "foo_should_bar")
        for f in result.findings
    )


def bdd_test_conventions_should_fail_when_a_body_has_fewer_than_three_blocks():
    src = "def foo_should_bar_when_baz():\n    x = 1\n    assert x\n"

    result = BddTestConventions().check(FakeWorkspace(files={"tests/t.py": src}))

    assert result.state is State.FAIL


def bdd_test_conventions_should_pass_when_a_name_has_should_and_when():
    ws = FakeWorkspace(files={"tests/t.py": _GWT})

    result = BddTestConventions().check(ws)

    assert result.state is State.PASS


def bdd_test_conventions_should_pass_when_a_helper_is_private():
    ws = FakeWorkspace(
        files={"tests/t.py": "def _helper():\n    pass\n" + _GWT}
    )

    result = BddTestConventions().check(ws)

    assert result.state is State.PASS


def bdd_test_conventions_should_bite_its_plants_when_checked_against_its_own_fixture(tmp_path):
    check = BddTestConventions()

    assert_bites(check, tmp_path)

    assert check.id


def bdd_test_conventions_should_pass_when_def_appears_inside_a_string():
    src = '''DOC = """
def test_foo():
    pass
"""
''' + _GWT
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions().check(ws)

    assert result.state is State.PASS


def bdd_test_conventions_should_be_discoverable_when_registered_as_an_entry_point():
    from ratch.registry import discover

    actual_plugin = discover().get('bdd-test-conventions')

    expected_plugin = BddTestConventions
    assert actual_plugin is expected_plugin


def bdd_test_conventions_should_fail_when_a_body_has_more_than_three_blocks():
    src = (
        "def foo_should_bar_when_baz():\n"
        "    x = 1\n\n"
        "    y = 2\n\n"
        "    assert x\n\n"
        "    assert y\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions().check(ws)

    assert result.state is State.FAIL


def bdd_test_conventions_should_fail_when_a_gap_holds_two_blank_lines():
    src = (
        "def foo_should_bar_when_baz():\n"
        "    x = 1\n\n"
        "\n"
        "    y = 2\n\n"
        "    assert x\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions().check(ws)

    assert result.state is State.FAIL


def bdd_test_conventions_should_pass_when_a_multiline_string_holds_a_blank_line():
    src = (
        "def foo_should_bar_when_baz():\n"
        "    first = 1\n"
        "\n"
        "    doc = '''a\n"
        "\n"
        "    b'''\n"
        "\n"
        "    assert doc\n"
    )

    result = BddTestConventions().check(
        FakeWorkspace(files={"tests/t.py": src}),
    )

    assert result.state is State.PASS


def bdd_test_conventions_should_pass_when_a_multiline_expression_holds_a_blank_line():
    src = (
        "def foo_should_bar_when_baz():\n"
        "    first = 1\n"
        "\n"
        "    values = [\n"
        "        1,\n"
        "\n"
        "        2,\n"
        "    ]\n"
        "\n"
        "    assert values\n"
    )

    result = BddTestConventions().check(
        FakeWorkspace(files={"tests/t.py": src}),
    )

    assert result.state is State.PASS


def bdd_test_conventions_should_pass_when_a_multiline_signature_holds_a_blank_line():
    src = (
        "def foo_should_bar_when_baz(\n"
        "    first,\n"
        "\n"
        "    second,\n"
        "):\n"
        "    x = 1\n"
        "\n"
        "    y = 2\n"
        "\n"
        "    assert x\n"
    )

    result = BddTestConventions().check(
        FakeWorkspace(files={"tests/t.py": src}),
    )

    assert result.state is State.PASS


def bdd_test_conventions_should_pass_when_an_async_signature_breaks_after_async():
    src = (
        "async \\\n"
        "def foo_should_bar_when_baz(\n"
        "    first,\n"
        "\n"
        "    second,\n"
        "):\n"
        "    x = 1\n"
        "\n"
        "    y = 2\n"
        "\n"
        "    assert x\n"
    )

    result = BddTestConventions().check(
        FakeWorkspace(files={"tests/t.py": src}),
    )

    assert result.state is State.PASS


def bdd_test_conventions_should_ignore_helpers_when_prefix_is_test_():
    src = (
        "def make_toml():\n    return 1\n"
        "def test_foo_should_bar_when_baz():\n"
        "    x = 1\n\n    y = 2\n\n    assert x\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(prefix="test_").check(ws)

    assert result.state is State.PASS


def bdd_test_conventions_should_skip_body_shape_when_blank_blocks_is_zero():
    src = "def foo_should_bar_when_baz():\n    x = 1\n    assert x\n"
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(blank_blocks=0).check(ws)

    assert result.state is State.PASS


def bdd_test_conventions_should_fail_when_a_standalone_comment_label_is_forbidden():
    src = (
        "def foo_should_bar_when_baz():\n"
        "    # given\n"
        "    assert 1\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(
        blank_blocks=0, forbid_comment_labels=("given",),
    ).check(ws)

    assert result.state is State.FAIL


def bdd_test_conventions_should_pass_when_a_comment_label_has_more_words():
    src = (
        "def foo_should_bar_when_baz():\n"
        "    # given the user asked\n"
        "    assert 1\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(
        blank_blocks=0, forbid_comment_labels=("given",),
    ).check(ws)

    assert result.state is State.PASS


def bdd_test_conventions_should_pass_when_require_when_is_false_and_a_name_has_no_condition():
    src = "def foo_should_bar():\n    x = 1\n\n    y = 2\n\n    assert x\n"
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(require_when=False).check(ws)

    assert result.state is State.PASS


def bdd_test_conventions_should_fail_when_a_test_class_method_has_a_bad_name():
    src = (
        "class TestThing:\n"
        "    def test_should_match_or_reject_when_input(self):\n"
        "        assert 1\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(
        prefix="test_", require_when=False, blank_blocks=0,
    ).check(ws)

    assert [f.anchor for f in result.findings] == [
        "test_should_match_or_reject_when_input",
    ]


def bdd_test_conventions_should_fail_when_a_nested_test_class_method_has_a_bad_name():
    src = (
        "class TestOuter:\n"
        "    class TestInner:\n"
        "        def test_bad(self):\n"
        "            assert 1\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(
        prefix="test_", require_when=False, blank_blocks=0,
    ).check(ws)

    assert [f.anchor for f in result.findings] == ["test_bad"]


def bdd_test_conventions_should_ignore_a_method_when_the_class_is_not_a_test_class():
    src = (
        "class Helper:\n"
        "    def test_bad(self):\n"
        "        assert 1\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(
        prefix="test_", require_when=False, blank_blocks=0,
    ).check(ws)

    assert result.state is State.PASS


def bdd_test_conventions_should_skip_fixture_decorated_defs_when_names_start_with_test():
    src = (
        "import pytest\n"
        "from pytest import fixture\n"
        "@pytest.fixture\n"
        "def test_salt():\n"
        "    return 1\n"
        "@fixture()\n"
        "def test_other():\n"
        "    return 2\n"
        "class TestThing:\n"
        "    @pytest.fixture\n"
        "    def test_value(self):\n"
        "        return 3\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(
        prefix="test_", require_when=False, blank_blocks=0,
    ).check(ws)

    assert result.state is State.PASS


def bdd_test_conventions_should_be_vacuous_when_only_conftest_exists():
    ws = FakeWorkspace(
        files={"tests/conftest.py": "def helper():\n    return 1\n"},
    )

    result = BddTestConventions().check(ws)

    assert result.state is State.VACUOUS
    assert result.examined_n == 0


def bdd_test_conventions_should_skip_lifecycle_hooks_and_flag_helpers_when_prefix_is_empty():
    src = (
        "class TestThing:\n"
        "    def setUp(self):\n"
        "        self.x = 1\n"
        "    def tearDown(self):\n"
        "        self.x = 0\n"
        "    def foo_should_bar_when_x(self):\n"
        "        assert self.x\n"
        "    def make_user(self):\n"
        "        return 1\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(blank_blocks=0).check(ws)

    assert [f.anchor for f in result.findings] == ["make_user"]


def bdd_test_conventions_should_fail_when_a_test_class_method_has_the_wrong_body_shape():
    src = (
        "class TestThing:\n"
        "    def foo_should_bar_when_baz(self):\n"
        "        x = 1\n"
        "        assert x\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(prefix="").check(ws)

    assert [f.message for f in result.findings] == [
        "bdd shape: foo_should_bar_when_baz",
    ]


def bdd_test_conventions_should_scan_only_selected_paths_when_configured():
    ws = FakeWorkspace(files={
        "tests/test_bad.py": "def test_bad():\n    pass\n",
        "tests/decision_table_x.py": "def test_bad():\n    pass\n",
    })

    result = BddTestConventions(
        prefix="test_", require_when=False, blank_blocks=0,
        paths=("tests/decision_table_*.py",),
    ).check(ws)

    assert result.examined_n == 1
    assert [f.path for f in result.findings] == [
        "tests/decision_table_x.py",
    ]


def bdd_test_conventions_should_skip_excluded_paths_when_configured():
    ws = FakeWorkspace(files={
        "tests/helpers/test_bad.py": "def test_bad():\n    pass\n",
        "tests/test_good.py": "def test_foo_should_bar_when_x():\n    assert 1\n",
    })

    result = BddTestConventions(
        prefix="test_", require_when=False, blank_blocks=0,
        exclude_paths=("tests/helpers/**",),
    ).check(ws)

    assert result.examined_n == 1
    assert result.state is State.PASS


def bdd_test_conventions_should_fail_when_a_long_body_has_no_blank_grouping():
    src = (
        "def test_big_should_group_when_long():\n"
        "    a = 1\n"
        "    b = 2\n"
        "    c = 3\n"
        "    d = 4\n"
        "    e = 5\n"
        "    f = 6\n"
        "    g = 7\n"
        "    h = 8\n"
        "    i = 9\n"
        "    assert a\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(
        prefix="test_", require_when=False, blank_blocks=0,
        grouped_over=(10, 2),
    ).check(ws)

    assert [f.message for f in result.findings] == [
        "bdd shape: test_big_should_group_when_long",
    ]


def bdd_test_conventions_should_pass_when_a_long_body_has_two_groups():
    src = (
        "def test_split_should_pass_when_grouped():\n"
        "    a = 1\n"
        "    b = 2\n"
        "    c = 3\n"
        "    d = 4\n"
        "    assert a\n"
        "\n"
        "    e = 5\n"
        "    f = 6\n"
        "    g = 7\n"
        "    h = 8\n"
        "    assert e\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(
        prefix="test_", require_when=False, blank_blocks=0,
        grouped_over=(10, 2),
    ).check(ws)

    assert result.state is State.PASS


def bdd_test_conventions_should_pass_when_a_long_body_has_three_groups():
    src = (
        "def test_three_should_pass_when_grouped():\n"
        "    a = 1\n"
        "    b = 2\n"
        "    c = 3\n"
        "    assert a\n"
        "\n"
        "    d = 4\n"
        "    e = 5\n"
        "    assert d\n"
        "\n"
        "    f = 6\n"
        "    assert f\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(
        prefix="test_", require_when=False, blank_blocks=0,
        grouped_over=(10, 2),
    ).check(ws)

    assert result.state is State.PASS


def bdd_test_conventions_should_skip_grouped_shape_when_the_body_is_short():
    src = (
        "def test_short_should_pass_when_below_lines():\n"
        "    a = 1\n"
        "    b = 2\n"
        "    c = 3\n"
        "    d = 4\n"
        "    e = 5\n"
        "    f = 6\n"
        "    g = 7\n"
        "    h = 8\n"
        "    assert a\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(
        prefix="test_", require_when=False, blank_blocks=0,
        grouped_over=(10, 2),
    ).check(ws)

    assert result.state is State.PASS


def bdd_test_conventions_should_skip_grouped_shape_when_there_is_one_statement():
    src = (
        "def test_assign_should_pass_when_one_statement():\n"
        "    values = [\n"
        "        1,\n"
        "        2,\n"
        "        3,\n"
        "        4,\n"
        "        5,\n"
        "        6,\n"
        "        7,\n"
        "        8,\n"
        "        9,\n"
        "        10,\n"
        "    ]\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(
        prefix="test_", require_when=False, blank_blocks=0,
        grouped_over=(10, 2),
    ).check(ws)

    assert result.state is State.PASS


def bdd_test_conventions_should_raise_when_grouped_over_is_used_with_exact_blank_blocks():
    options = {"grouped_over": (10, 2)}

    with pytest.raises(ValueError) as raised:
        BddTestConventions(**options)

    assert "blank_blocks=0" in str(raised.value)


def bdd_test_conventions_should_raise_when_grouped_over_is_not_two_positive_ints():
    invalid = [(0, 2), (10, 0), (True, 2), (10,), "ab"]

    errors = []
    for value in invalid:
        try:
            BddTestConventions(blank_blocks=0, grouped_over=value)
        except ValueError as exc:
            errors.append(str(exc))

    assert len(errors) == len(invalid)


def bdd_test_conventions_should_apply_grouped_shape_when_a_test_class_method_is_long():
    src = (
        "class TestThing:\n"
        "    def test_big_should_group_when_long(self):\n"
        "        a = 1\n"
        "        b = 2\n"
        "        c = 3\n"
        "        d = 4\n"
        "        e = 5\n"
        "        f = 6\n"
        "        g = 7\n"
        "        h = 8\n"
        "        i = 9\n"
        "        assert a\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(
        prefix="test_", require_when=False, blank_blocks=0,
        grouped_over=(10, 2),
    ).check(ws)

    assert [f.message for f in result.findings] == [
        "bdd shape: test_big_should_group_when_long",
    ]


def bdd_test_conventions_should_pass_when_a_long_docstring_wraps_one_real_statement():
    src = (
        "def test_doc_should_pass_when_only_one_real_statement():\n"
        "    \"\"\"Line one.\n"
        "    Line two.\n"
        "    Line three.\n"
        "    Line four.\n"
        "    Line five.\n"
        "    Line six.\n"
        "    Line seven.\n"
        "    Line eight.\n"
        "    \"\"\"\n"
        "    for item in range(3):\n"
        "        assert item >= 0\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(
        prefix="test_", require_when=False, blank_blocks=0,
        grouped_over=(10, 2),
    ).check(ws)

    assert result.state is State.PASS


def bdd_test_conventions_should_fail_when_a_docstring_wraps_an_ungrouped_long_body():
    src = (
        "def test_doc_should_fail_when_real_body_has_no_grouping():\n"
        "    \"\"\"Short docstring.\"\"\"\n"
        "    a = 1\n"
        "    b = 2\n"
        "    c = 3\n"
        "    d = 4\n"
        "    e = 5\n"
        "    f = 6\n"
        "    g = 7\n"
        "    h = 8\n"
        "    i = 9\n"
        "    assert a\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(
        prefix="test_", require_when=False, blank_blocks=0,
        grouped_over=(10, 2),
    ).check(ws)

    assert [f.message for f in result.findings] == [
        "bdd shape: test_doc_should_fail_when_real_body_has_no_grouping",
    ]


def bdd_test_conventions_should_fail_when_only_a_blank_after_the_docstring_exists():
    src = (
        "def test_doc_gap_should_not_count_as_grouping():\n"
        "    \"\"\"Short docstring.\"\"\"\n"
        "\n"
        "    a = 1\n"
        "    b = 2\n"
        "    c = 3\n"
        "    d = 4\n"
        "    e = 5\n"
        "    f = 6\n"
        "    g = 7\n"
        "    h = 8\n"
        "    i = 9\n"
        "    assert a\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(
        prefix="test_", require_when=False, blank_blocks=0,
        grouped_over=(10, 2),
    ).check(ws)

    assert [f.message for f in result.findings] == [
        "bdd shape: test_doc_gap_should_not_count_as_grouping",
    ]


def bdd_test_conventions_should_pass_when_real_statements_are_grouped_after_a_docstring():
    src = (
        "def test_doc_should_pass_when_real_body_is_grouped():\n"
        "    \"\"\"Short docstring.\"\"\"\n"
        "\n"
        "    a = 1\n"
        "    b = 2\n"
        "    c = 3\n"
        "    d = 4\n"
        "    assert a\n"
        "\n"
        "    e = 5\n"
        "    f = 6\n"
        "    g = 7\n"
        "    h = 8\n"
        "    assert e\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(
        prefix="test_", require_when=False, blank_blocks=0,
        grouped_over=(10, 2),
    ).check(ws)

    assert result.state is State.PASS


def bdd_test_conventions_should_pass_when_a_body_is_docstring_only_with_grouped_over():
    src = (
        "def test_doc_should_pass_when_only_a_docstring():\n"
        "    \"\"\"Only docs.\"\"\"\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = BddTestConventions(
        prefix="test_", require_when=False, blank_blocks=0,
        grouped_over=(1, 1),
    ).check(ws)

    assert result.state is State.PASS


def bdd_test_conventions_should_bite_configurations_when_prefix_paths_and_labels_are_non_default(tmp_path):
    from ratch.testing import assert_bites
    check = BddTestConventions(
        prefix="check_", paths=("pkg/tests/**",),
        blank_blocks=0, forbid_comment_labels=("slow",),
    )

    assert_bites(check, tmp_path)

    assert check.id


def bdd_test_conventions_should_bite_configurations_when_grouped_over_and_single_block(tmp_path):
    from ratch.testing import assert_bites
    grouped = BddTestConventions(blank_blocks=0, grouped_over=(3, 2))
    single = BddTestConventions(blank_blocks=1)

    results = []
    for check in (grouped, single):
        assert_bites(check, tmp_path)
        results.append(check.id)

    assert results == ["bdd-test-conventions", "bdd-test-conventions"]
