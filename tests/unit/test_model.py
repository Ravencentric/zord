from __future__ import annotations

from collections.abc import AsyncIterator, Iterator

import pytest

from zord import task
from zord.errors import InvalidTaskIdError, TaskError, UnsupportedTaskFunctionError
from zord.model import Task, TaskFn, TaskId


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("greet", "greet"),
        ("my_task", "my-task"),
        ("task2", "task2"),
        ("a", "a"),
        ("éfoo", "éfoo"),
    ],
)
def test_task_id_accepts_and_normalizes_valid_names(raw: str, expected: str) -> None:
    assert TaskId.new(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "_foo",
        "9foo",
        "foo-",
        "my task",
        "foo\x00bar",
    ],
    ids=[
        "empty",
        "leading-underscore",
        "leading-digit",
        "trailing-hyphen",
        "whitespace",
        "non-printable",
    ],
)
def test_task_id_rejects_invalid_names(raw: str) -> None:
    assert TaskId.new(raw) is None


def test_task_from_fn_uses_function_name_and_cleaned_docstring() -> None:
    @task
    def build_docs() -> None:
        """Build documentation.

        Generates HTML output for the site.
        """

    built = Task.from_fn(build_docs)

    assert built.id == "build-docs"
    assert built.default is False
    assert (
        built.description
        == "Build documentation.\n\nGenerates HTML output for the site."
    )


def test_task_from_fn_applies_decorator_overrides() -> None:
    @task(name="release_v2", description="  Ship it.\n  Now.\n", default=True)
    def deploy() -> None:
        """Ignored docstring."""

    built = Task.from_fn(deploy)

    assert built.id == "release-v2"
    assert built.description == "Ship it.\nNow."
    assert built.default is True


def test_task_from_fn_rejects_undecorated_function() -> None:
    def plain() -> None: ...

    with pytest.raises(TypeError, match="not decorated with @task"):
        Task.from_fn(plain)  # pyrefly: ignore[bad-argument-type]


def test_task_from_fn_rejects_invalid_override_name() -> None:
    @task(name="deploy-")
    def deploy() -> None: ...

    with pytest.raises(InvalidTaskIdError) as excinfo:
        Task.from_fn(deploy)

    assert excinfo.value.ids == ("deploy-",)


def test_task_rejects_async_function() -> None:
    async def async_job() -> None: ...

    decorated = task(async_job)  # pyrefly: ignore[partially-unknown-type]
    with pytest.raises(UnsupportedTaskFunctionError) as excinfo:
        Task.from_fn(decorated)  # pyrefly: ignore[partially-unknown-type]

    assert excinfo.value.id == "async-job"
    assert excinfo.value.kind == "async"


def test_task_rejects_generator_function() -> None:
    @task
    def gen_job() -> Iterator[None]:
        yield

    with pytest.raises(UnsupportedTaskFunctionError) as excinfo:
        Task.from_fn(gen_job)

    assert excinfo.value.id == "gen-job"
    assert excinfo.value.kind == "generator"


def test_task_rejects_async_generator_function() -> None:
    @task
    async def async_gen_job() -> AsyncIterator[None]:
        yield

    fn: TaskFn[..., object] = async_gen_job
    with pytest.raises(UnsupportedTaskFunctionError) as excinfo:
        Task.from_fn(fn)

    assert excinfo.value.id == "async-gen-job"
    assert excinfo.value.kind == "async generator"


def test_task_call_forwards_positional_and_keyword_arguments() -> None:
    received: list[tuple[str, int]] = []

    @task
    def greet(name: str = "world", *, count: int = 1) -> None:
        received.append((name, count))

    built = Task.from_fn(greet)
    built.call("alice", count=3)

    assert received == [("alice", 3)]


def test_task_call_wraps_exceptions_in_task_error() -> None:
    @task
    def boom() -> None:
        raise ValueError("bad config")

    built = Task.from_fn(boom)

    with pytest.raises(TaskError) as excinfo:
        built.call()

    assert excinfo.value.id == "boom"
    assert isinstance(excinfo.value.__cause__, ValueError)
    assert str(excinfo.value.__cause__) == "bad config"


def test_task_call_wraps_system_exit_in_task_error() -> None:
    @task
    def bail() -> None:
        raise SystemExit(0)

    built = Task.from_fn(bail)

    with pytest.raises(TaskError) as excinfo:
        built.call()

    assert excinfo.value.id == "bail"
    assert isinstance(excinfo.value.__cause__, SystemExit)
    assert excinfo.value.__cause__.code == 0
