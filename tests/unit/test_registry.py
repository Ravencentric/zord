from __future__ import annotations

from pathlib import Path
from textwrap import dedent

import pytest

from zord import task
from zord.errors import (
    DuplicateTaskIdError,
    InvalidTaskFileError,
    InvalidTaskIdError,
    TaskFileNotFoundError,
    UndefinedTaskIdError,
    ZordError,
)
from zord.registry import TaskRegistry


def test_from_tasks_preserves_declaration_order_and_defaults() -> None:
    @task(default=True)
    def lint() -> None: ...

    @task
    def build() -> None: ...

    @task(default=True)
    def test() -> None: ...

    registry = TaskRegistry.from_tasks(lint, build, test)

    assert registry.ids() == ("lint", "build", "test")
    assert [t.id for t in registry.all()] == ["lint", "build", "test"]
    assert [t.id for t in registry.default()] == ["lint", "test"]


def test_from_tasks_rejects_duplicate_resolved_ids() -> None:
    @task
    def build_docs() -> None: ...

    @task(name="build-docs")
    def docs() -> None: ...

    with pytest.raises(DuplicateTaskIdError) as excinfo:
        TaskRegistry.from_tasks(build_docs, docs)

    assert excinfo.value.id == "build-docs"


def test_get_normalizes_underscores_to_hyphens() -> None:
    @task
    def build_docs() -> None: ...

    registry = TaskRegistry.from_tasks(build_docs)

    assert registry.get("build-docs").id == "build-docs"
    assert registry.get("build_docs").id == "build-docs"


def test_get_rejects_invalid_id() -> None:
    registry = TaskRegistry.from_tasks()

    with pytest.raises(InvalidTaskIdError) as excinfo:
        registry.get("0invalid")

    assert excinfo.value.ids == ("0invalid",)


def test_get_rejects_unknown_id() -> None:
    @task
    def lint() -> None: ...

    registry = TaskRegistry.from_tasks(lint)

    with pytest.raises(UndefinedTaskIdError) as excinfo:
        registry.get("deploy")

    assert excinfo.value.ids == ("deploy",)


def test_select_returns_tasks_in_requested_order_including_duplicates() -> None:
    @task
    def lint() -> None: ...

    @task
    def test() -> None: ...

    registry = TaskRegistry.from_tasks(lint, test)

    selected = registry.select(("test", "lint", "test"))

    assert [t.id for t in selected] == ["test", "lint", "test"]


def test_select_collects_all_invalid_ids_before_missing_ids() -> None:
    @task
    def lint() -> None: ...

    registry = TaskRegistry.from_tasks(lint)

    with pytest.raises(InvalidTaskIdError) as excinfo:
        registry.select(("lint", "0bad", "unknown", "bad-"))

    assert excinfo.value.ids == ("0bad", "bad-")


def test_select_collects_all_undefined_ids() -> None:
    @task
    def lint() -> None: ...

    registry = TaskRegistry.from_tasks(lint)

    with pytest.raises(UndefinedTaskIdError) as excinfo:
        registry.select(("lint", "missing-a", "missing-b"))

    assert excinfo.value.ids == ("missing-a", "missing-b")


def test_load_discovers_only_decorated_functions_from_file(tmp_path: Path) -> None:
    task_file = tmp_path / "tasks.py"
    task_file.write_text(
        dedent(
            """\
            from zord import task

            def helper() -> None: ...

            @task(default=True)
            def check() -> None: ...

            @task
            def build() -> None: ...
            """
        ),
        encoding="utf-8",
    )

    registry = TaskRegistry.load(task_file)

    assert registry.ids() == ("check", "build")
    assert [t.id for t in registry.default()] == ["check"]


def test_load_raises_when_file_does_not_exist(tmp_path: Path) -> None:
    missing = tmp_path / "tasks.py"

    with pytest.raises(TaskFileNotFoundError) as excinfo:
        TaskRegistry.load(missing)

    assert excinfo.value.file == missing


def test_load_wraps_module_runtime_error_in_invalid_task_file_error(
    tmp_path: Path,
) -> None:
    task_file = tmp_path / "tasks.py"
    task_file.write_text('raise RuntimeError("boom")\n', encoding="utf-8")

    with pytest.raises(InvalidTaskFileError) as excinfo:
        TaskRegistry.load(task_file)

    assert excinfo.value.file == task_file
    assert isinstance(excinfo.value.__cause__, RuntimeError)


def test_load_wraps_system_exit_in_invalid_task_file_error(tmp_path: Path) -> None:
    task_file = tmp_path / "tasks.py"
    task_file.write_text("raise SystemExit(0)\n", encoding="utf-8")

    with pytest.raises(InvalidTaskFileError) as excinfo:
        TaskRegistry.load(task_file)

    assert excinfo.value.file == task_file
    assert isinstance(excinfo.value.__cause__, SystemExit)


def test_load_propagates_zord_error_without_wrapping(tmp_path: Path) -> None:
    task_file = tmp_path / "tasks.py"
    task_file.write_text(
        dedent(
            """\
            from zord.errors import ZordError
            raise ZordError("custom error")
            """
        ),
        encoding="utf-8",
    )

    with pytest.raises(ZordError, match="custom error") as excinfo:
        TaskRegistry.load(task_file)

    assert type(excinfo.value) is ZordError
