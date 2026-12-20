import importlib
import importlib.util

from ratch.testing import assert_bites

_ROOT = importlib.import_module("tests.repo_root").ROOT
_SPEC = importlib.util.spec_from_file_location(
    "custom_check_example", _ROOT / "examples" / "custom_check.py",
)
assert _SPEC is not None and _SPEC.loader is not None
_EXAMPLE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_EXAMPLE)
NoExampleToken = _EXAMPLE.NoExampleToken


def custom_check_example_should_bite_its_plants_when_checked_against_its_own_fixture(tmp_path):
    check = NoExampleToken()

    assert_bites(check, tmp_path)

    assert check.id


def custom_check_example_should_declare_four_headings_when_loaded():
    headings = ("Rule:", "Why:", "Proven in:", "Not this:")
    doc = NoExampleToken.__doc__ or ""

    missing = [heading for heading in headings if heading not in doc]

    assert missing == []
