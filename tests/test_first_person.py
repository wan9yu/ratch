from ratch.checks.first_person import NoFirstPerson
from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites


def no_first_person_should_fail_when_a_prose_line_says_we():
    ws = FakeWorkspace(files={"doc.md": "Here we shipped it.\n"})

    result = NoFirstPerson().check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("no-first-person", "doc.md", "Here we shipped it.")
        for f in result.findings
    )


def no_first_person_should_fail_when_a_prose_line_says_capital_i():
    ws = FakeWorkspace(files={"doc.md": "Then I decided.\n"})

    result = NoFirstPerson().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].line == 1


def no_first_person_should_fail_when_a_prose_line_says_our():
    ws = FakeWorkspace(files={"doc.md": "This is our plan.\n"})

    result = NoFirstPerson().check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("no-first-person", "doc.md", "This is our plan.")
        for f in result.findings
    )


def no_first_person_should_fail_when_a_prose_line_says_us():
    ws = FakeWorkspace(files={"doc.md": "It helps us ship.\n"})

    result = NoFirstPerson().check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("no-first-person", "doc.md", "It helps us ship.")
        for f in result.findings
    )


def no_first_person_should_pass_when_prose_is_impersonal():
    ws = FakeWorkspace(files={"README.md": "The ratchet turns one way.\n"})

    result = NoFirstPerson().check(ws)

    assert result.state is State.PASS
    assert result.findings == []


def no_first_person_should_be_vacuous_when_no_prose_file_is_in_scope():
    ws = FakeWorkspace(files={"src/mod.py": "we = 1  # code, not prose\n"})

    result = NoFirstPerson().check(ws)

    assert result.state is State.VACUOUS


def no_first_person_should_pass_when_a_prose_line_says_i_slash_o():
    ws = FakeWorkspace(files={"doc.md": "The I/O boundary is the sole seam.\n"})

    result = NoFirstPerson().check(ws)

    assert result.state is State.PASS
    assert result.findings == []


def no_first_person_should_pass_when_prose_uses_a_lowercase_i_as_a_variable():
    ws = FakeWorkspace(files={"doc.md": "The loop uses i as its counter.\n"})

    result = NoFirstPerson().check(ws)

    assert result.state is State.PASS


def no_first_person_should_pass_when_prose_says_i_e():
    ws = FakeWorkspace(files={"doc.md": "Use the gate, i.e. the blocking check.\n"})

    result = NoFirstPerson().check(ws)

    assert result.state is State.PASS


def no_first_person_should_pass_when_prose_says_us_as_an_uppercase_acronym():
    ws = FakeWorkspace(files={"doc.md": "The US-ASCII encoding is fine.\n"})

    result = NoFirstPerson().check(ws)

    assert result.state is State.PASS


def no_first_person_should_fail_when_a_prose_line_contains_cjk_self():
    ws = FakeWorkspace(files={"doc.md": "这是我的计划。\n"})

    result = NoFirstPerson().check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("no-first-person", "doc.md", "这是我的计划。")
        for f in result.findings
    )


def no_first_person_should_pass_on_team_we_cjk_when_polarity_allows_it():
    ws = FakeWorkspace(files={"doc.md": "这是我们的计划。\n"})

    result = NoFirstPerson(polarity="allow-team-we").check(ws)

    assert result.state is State.PASS
    assert result.findings == []


def no_first_person_should_still_fail_when_bare_cjk_self_appears_under_allow_team_we():
    ws = FakeWorkspace(files={"doc.md": "我做的。\n"})

    result = NoFirstPerson(polarity="allow-team-we").check(ws)

    assert result.state is State.FAIL


def no_first_person_should_pass_when_english_we_appears_under_allow_team_we():
    ws = FakeWorkspace(files={"doc.md": "Here we shipped it.\n"})

    result = NoFirstPerson(polarity="allow-team-we").check(ws)

    assert result.state is State.PASS


def no_first_person_should_bite_every_plant_when_checked_against_its_own_fixture(tmp_path):
    check = NoFirstPerson()

    assert_bites(check, tmp_path)

    assert check.id


def no_first_person_should_be_discoverable_when_registered_as_an_entry_point():
    from ratch.registry import discover

    actual_plugin = discover().get('no-first-person')

    expected_plugin = NoFirstPerson
    assert actual_plugin is expected_plugin


def no_first_person_should_skip_a_file_when_it_is_excluded():
    ws = FakeWorkspace(files={
        "README.md": "We write prose.\n",
        "docs/quotes.md": "We quote.\n",
    })

    result = NoFirstPerson(exclude_paths=("docs/**",)).check(ws)

    assert result.examined_n == 1
    assert [f.path for f in result.findings] == ["README.md"]


def no_first_person_should_match_nested_markdown_when_the_default_glob_is_used():
    ws = FakeWorkspace(files={"docs/guide.md": "We write prose.\n"})

    result = NoFirstPerson().check(ws)

    assert result.state is State.FAIL
    assert result.examined_n == 1


def no_first_person_should_ignore_code_when_strip_code_is_true():
    text = (
        "Intro line.\n"
        "\n"
        "```python\n"
        "we = 'Inside fence'\n"
        "```\n"
        "`we inside inline`\n"
        "We remain prose.\n"
    )
    ws = FakeWorkspace(files={"docs/guide.md": text})

    result = NoFirstPerson(strip_code=True).check(ws)

    assert [f.line for f in result.findings] == [7]
    assert "We remain prose." in result.findings[0].anchor


def no_first_person_should_report_code_when_strip_code_is_false():
    ws = FakeWorkspace(files={"README.md": "```python\nwe = 1\n```\n"})

    result = NoFirstPerson().check(ws)

    assert result.state is State.FAIL
    assert len(result.findings) == 1


def no_first_person_should_flag_the_collective_cjk_token_when_polarity_is_forbid_all():
    ws = FakeWorkspace(files={"docs/zh.md": "我们来做这件事。\n"})

    result = NoFirstPerson().check(ws)

    assert result.state is State.FAIL


def no_first_person_should_pass_the_collective_cjk_token_when_team_we_is_allowed():
    ws = FakeWorkspace(files={
        "docs/zh.md": "我们来做这件事。\n",
        "docs/solo.md": "我来了。\n",
    })

    result = NoFirstPerson(polarity="allow-team-we").check(ws)

    assert [f.path for f in result.findings] == ["docs/solo.md"]


def no_first_person_should_bite_when_paths_uses_a_doubled_star_glob(tmp_path):
    check = NoFirstPerson(paths=("docs/**/*.md",))

    assert_bites(check, tmp_path)

    assert check.id


def no_first_person_should_ignore_multi_backtick_spans_when_strip_code_is_true():
    text = (
        "Use ``we inside double`` and ```we inside triple``` here.\n"
        "We remain prose.\n"
    )
    ws = FakeWorkspace(files={"docs/guide.md": text})

    result = NoFirstPerson(strip_code=True).check(ws)

    assert [f.line for f in result.findings] == [2]
    assert "We remain prose." in result.findings[0].anchor


def no_first_person_should_flag_an_unmatched_backtick_run_when_strip_code_is_true():
    ws = FakeWorkspace(files={"docs/guide.md": "`we without a close\n"})

    result = NoFirstPerson(strip_code=True).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].line == 1


def no_first_person_should_fail_when_docstrings_mode_scans_a_python_docstring():
    ws = FakeWorkspace(files={
        "pkg/mod.py": (
            "def helper():\n"
            "    \"\"\"I explain the rule.\"\"\"\n"
            "    return 1\n"
        ),
    })

    result = NoFirstPerson(docstrings=True).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].line == 2


def no_first_person_should_pass_when_docstrings_mode_ignores_code_strings_and_comments():
    ws = FakeWorkspace(files={
        "pkg/mod.py": (
            "\"\"\"Clean module.\"\"\"\n"
            "def helper():\n"
            "    # I comment\n"
            "    text = 'I string'\n"
            "    return text\n"
        ),
    })

    result = NoFirstPerson(docstrings=True).check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


def no_first_person_should_include_markdown_and_python_when_docstrings_mode_is_enabled():
    ws = FakeWorkspace(files={
        "README.md": "I see.\n",
        "pkg/mod.py": '\"\"\"We do.\"\"\"\n',
    })

    result = NoFirstPerson(docstrings=True).check(ws)

    assert [f.path for f in result.findings] == ["README.md", "pkg/mod.py"]


def no_first_person_should_keep_explicit_paths_when_docstrings_mode_is_enabled():
    ws = FakeWorkspace(files={
        "README.md": "Clean prose.\n",
        "pkg/mod.py": '\"\"\"I am out of scope.\"\"\"\n',
    })

    result = NoFirstPerson(
        docstrings=True, paths=("*.md",),
    ).check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


def no_first_person_should_forward_unparseable_count_when_docstrings_mode_parses_python():
    ws = FakeWorkspace(files={"pkg/bad.py": "def broken(:\n"})

    result = NoFirstPerson(docstrings=True).check(ws)

    assert result.unparseable_n == 1


def no_first_person_should_bite_its_docstring_plants_when_checked_against_its_own_fixture(tmp_path):
    check = NoFirstPerson(docstrings=True)

    assert_bites(check, tmp_path)

    assert check.id


def no_first_person_should_keep_ast_line_numbers_when_a_docstring_contains_a_form_feed():
    ws = FakeWorkspace(files={
        "pkg/mod.py": 'def helper():\n    """\x0cI am here."""\n',
    })

    result = NoFirstPerson(docstrings=True).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].line == 2
