from __future__ import annotations

import pytest

from zord.errors import UndefinedTaskIdError, ZordError
from zord.model import TaskId


def test_causes_follows_implicit_context() -> None:
    with pytest.raises(ZordError) as excinfo:
        try:
            raise ConnectionError("connection refused")
        except ConnectionError:
            raise ZordError("upload failed")

    causes = excinfo.value.causes()
    assert len(causes) == 1
    assert isinstance(causes[0], ConnectionError)


def test_causes_respects_suppressed_context() -> None:
    with pytest.raises(ZordError) as excinfo:
        try:
            raise ConnectionError("connection refused")
        except ConnectionError:
            raise ZordError("upload failed") from None

    assert excinfo.value.causes() == []


def test_causes_prefers_explicit_cause_over_implicit_context() -> None:
    with pytest.raises(ZordError) as excinfo:
        try:
            raise ConnectionError("incidental context")
        except ConnectionError:
            raise ZordError("upload failed") from ValueError("explicit cause")

    causes = excinfo.value.causes()
    assert len(causes) == 1
    assert isinstance(causes[0], ValueError)


def test_causes_stops_when_exception_chain_cycles() -> None:
    first = RuntimeError("first")
    second = RuntimeError("second")
    first.__cause__ = second
    second.__cause__ = first

    error = ZordError("task failed")
    error.__cause__ = first

    assert error.causes() == [first, second]


def test_undefined_task_id_suggests_close_matches() -> None:
    error = UndefinedTaskIdError("tset", "lnt")
    available = (TaskId("test"), TaskId("lint"), TaskId("deploy"))

    assert error.suggest(available) == ["'test'", "'lint'"]


def test_undefined_task_id_returns_empty_suggestions_when_nothing_matches() -> None:
    error = UndefinedTaskIdError("zzzzzz")
    available = (TaskId("test"), TaskId("lint"))

    assert error.suggest(available) == []
