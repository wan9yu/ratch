import argparse
import importlib

from ratch.registry import discover
from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites

DocCliExamplesValid = importlib.import_module(
    "ratch.checks.doc_cli"
).DocCliExamplesValid


def doc_cli_examples_valid_should_fail_when_a_ratch_verb_is_unknown():
    ws = FakeWorkspace(files={"README.md": "run `ratch frobnicate` please\n"})

    result = DocCliExamplesValid().check(ws)

    assert result.state is State.FAIL


def doc_cli_examples_valid_should_pass_when_examples_match_argparse():
    ws = FakeWorkspace(files={'README.md': 'run `ratch check`\n'})

    actual_state = DocCliExamplesValid().check(ws).state

    expected_state = State.PASS
    assert actual_state is expected_state


def doc_cli_examples_valid_should_bite_its_plants_when_checked_against_its_own_fixture(tmp_path):
    check = DocCliExamplesValid()

    assert_bites(check, tmp_path)

    assert check.id


def doc_cli_examples_valid_should_be_discoverable_when_registered_as_an_entry_point():
    catalog = discover()

    loaded = catalog.get("doc-cli-examples-valid")

    assert loaded is DocCliExamplesValid


def doc_cli_examples_valid_should_ignore_other_markdown_when_paths_selects_readme():
    ws = FakeWorkspace(files={
        "README.md": "`ratch check`\n",
        "notes.md": "`ratch frobnicate`\n",
    })

    result = DocCliExamplesValid(paths=("README.md",)).check(ws)

    assert result.state is State.PASS


def doc_cli_examples_valid_should_be_vacuous_when_no_command_is_extracted():
    ws = FakeWorkspace(files={
        "README.md": "prose only\n",
        "docs/guide.md": "# Guide\n",
    })

    result = DocCliExamplesValid().check(ws)

    assert result.state is State.VACUOUS
    assert result.examined_n == 0


def doc_cli_examples_valid_should_count_commands_not_files_when_two_examples_exist():
    ws = FakeWorkspace(files={
        "README.md": "`ratch check` and `ratch list`\n",
        "docs/notes.md": "no commands here\n",
    })

    result = DocCliExamplesValid().check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 2


def doc_cli_examples_valid_should_ignore_prose_when_a_python_fence_precedes_a_bash_fence():
    text = (
        "```python\n"
        "x = 1\n"
        "```\n"
        "ratch evaluates your text from **your perspective**\n"
        "```bash\n"
        "ratch frobnicate\n"
        "```\n"
    )
    ws = FakeWorkspace(files={"README.md": text})

    result = DocCliExamplesValid(inline=False).check(ws)

    assert [f.anchor for f in result.findings] == ["frobnicate"]


def doc_cli_examples_valid_should_skip_usage_blocks_when_fences_lack_a_shell_language():
    text = (
        "```\n"
        "ratch [options]\n"
        "```\n"
        "```text\n"
        "ratch [input] [options]\n"
        "```\n"
    )
    ws = FakeWorkspace(files={"docs/cli.md": text})

    result = DocCliExamplesValid(inline=False).check(ws)

    assert result.state is State.VACUOUS


def doc_cli_examples_valid_should_parse_commands_when_shell_syntax_is_stripped():
    text = (
        "```bash\n"
        "$ ratch check --compact  # note\n"
        "ratch list | head -1\n"
        "ratch check 2>&1\n"
        "ratch check 2> log.txt\n"
        "ratch check 2>> log.txt\n"
        "ratch check < input.txt\n"
        "ratch check && echo done\n"
        "ratch list ; echo done\n"
        "ratch describe \\\n"
        "  no-forbidden-literal\n"
        "```\n"
    )
    ws = FakeWorkspace(files={"README.md": text})

    result = DocCliExamplesValid(inline=False).check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 9


def doc_cli_examples_valid_should_ignore_inline_spans_when_inline_is_false():
    ws = FakeWorkspace(files={"README.md": "`ratch frobnicate`\n"})

    result = DocCliExamplesValid(inline=False).check(ws)

    assert result.state is State.VACUOUS


def doc_cli_examples_valid_should_recognize_an_indented_shell_fence_when_info_has_extra_words():
    text = (
        "- step:\n"
        "    ```bash {linenos}\n"
        "    ratch frobnicate\n"
        "    ```\n"
    )
    ws = FakeWorkspace(files={"README.md": text})

    result = DocCliExamplesValid(inline=False).check(ws)

    assert [f.anchor for f in result.findings] == ["frobnicate"]


def doc_cli_examples_valid_should_keep_a_numeric_argument_when_it_precedes_a_pipe_and_a_spaced_redirect():
    def parser_fn():
        parser = argparse.ArgumentParser(prog="ratch")
        parser.add_argument("--min-surface", type=int)
        return parser
    text = (
        "```bash\n"
        "ratch --min-surface 2 | head -1\n"
        "ratch --min-surface 2 > out.txt\n"
        "```\n"
    )
    ws = FakeWorkspace(files={"README.md": text})

    result = DocCliExamplesValid(parser=parser_fn, inline=False).check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 2


def doc_cli_examples_valid_should_keep_quoted_and_escaped_operators_when_parsing():
    def parser_fn():
        parser = argparse.ArgumentParser(prog="ratch")
        parser.add_argument("--name")
        return parser
    text = (
        "```bash\n"
        "ratch --name \"a|b\"\n"
        "ratch --name a\\|b\n"
        "```\n"
    )
    ws = FakeWorkspace(files={"README.md": text})

    result = DocCliExamplesValid(parser=parser_fn, inline=False).check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 2


def doc_cli_examples_valid_should_parse_a_tilde_shell_fence_when_used():
    text = "~~~sh\nratch frobnicate\n~~~\n"
    ws = FakeWorkspace(files={"README.md": text})

    result = DocCliExamplesValid(inline=False).check(ws)

    assert [f.anchor for f in result.findings] == ["frobnicate"]


def doc_cli_examples_valid_should_pass_when_an_example_exits_zero_for_help_and_version():
    ws = FakeWorkspace(files={
        "README.md": "`ratch --version` and `ratch check --help`\n",
    })

    result = DocCliExamplesValid().check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 2


def doc_cli_examples_valid_should_pass_when_a_subcommand_help_exits_zero():
    ws = FakeWorkspace(files={
        "README.md": "`ratch check --help`\n",
    })

    result = DocCliExamplesValid().check(ws)

    assert result.state is State.PASS


def doc_cli_examples_valid_should_fail_when_a_subcommand_flag_is_unknown():
    ws = FakeWorkspace(files={
        "README.md": "`ratch check --no-such-flag`\n",
    })

    result = DocCliExamplesValid().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].message == (
        "unknown ratch argv: check --no-such-flag"
    )
