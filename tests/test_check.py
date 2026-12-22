import dataclasses

import pytest

from ratch.check import Check, Plant
from ratch.result import Result, State


class _StubCheck:
    """Rule: a conforming check exposes the full Check shape.

    Why: the Protocol is the contract every tier-A rule is held to.

    Proven in: tests/test_check.py

    Not this: a class that omits a required method or attribute.
    """

    id = "stub"

    def check(self, ws):
        return Result(check_id=self.id, state=State.PASS)

    def plants(self, ws):
        return []

    def fixture(self, kit):
        return object()


def stub_check_should_satisfy_the_protocol_when_it_exposes_the_full_shape():
    candidate: object = _StubCheck()

    conforms = isinstance(candidate, Check)  # pyright: ignore[reportGeneralTypeIssues]

    assert conforms


class _MinimalCheck:
    """Rule: a minimal check needs only the four required members.

    Why: optional members use strict getattr defaults.

    Proven in: tests/test_check.py

    Not this: a class omitting id or a required method.
    """

    id = "minimal"

    def check(self, ws):
        return Result(check_id=self.id, state=State.PASS)

    def plants(self, ws):
        return []

    def fixture(self, kit):
        return object()


def minimal_check_should_satisfy_the_protocol_when_only_required_members_exist():
    candidate: object = _MinimalCheck()

    conforms = isinstance(candidate, Check)  # pyright: ignore[reportGeneralTypeIssues]

    assert conforms


def stub_check_docstring_should_carry_four_headings_in_order_when_documented():
    doc = _StubCheck.__doc__

    text = doc or ""
    seen = [h for h in ("Rule:", "Why:", "Proven in:", "Not this:") if h in text]

    assert seen == ["Rule:", "Why:", "Proven in:", "Not this:"]


def plant_should_hold_label_workspace_and_expected_identity_when_constructed():
    ws = object()

    plant = Plant(label="content", planted_ws=ws, expected=("no-forbidden-literal", "a.py", "x"))

    assert plant.label == "content"
    assert plant.planted_ws is ws
    assert plant.expected == ("no-forbidden-literal", "a.py", "x")


def plant_should_be_frozen_when_a_field_is_reassigned():
    plant = Plant(label="content", planted_ws=object(), expected=("r", "p", "x"))

    with pytest.raises(dataclasses.FrozenInstanceError):
        plant.label = "other"  # type: ignore[misc]

    assert plant.label == "content"
