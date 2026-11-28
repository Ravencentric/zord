from __future__ import annotations

import importlib.util
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, overload

from .errors import (
    DuplicateTaskIdError,
    InvalidTaskFileError,
    InvalidTaskIdError,
    TaskFileNotFoundError,
    UndefinedTaskIdError,
    ZordError,
)
from .model import MARKER, NamedCallable, Task, TaskFn, TaskId, TaskSpec

if TYPE_CHECKING:
    from .model import TaskDecorator


@overload
def task[**P, R](fn: NamedCallable[P, R], /) -> TaskFn[P, R]: ...


@overload
def task[**P, R](
    *,
    name: str | None = None,
    description: str | None = None,
    default: bool = False,
) -> TaskDecorator[P, R]: ...


def task[**P, R](
    fn: NamedCallable[P, R] | None = None,
    /,
    *,
    name: str | None = None,
    description: str | None = None,
    default: bool = False,
) -> TaskFn[P, R] | TaskDecorator[P, R]:
    spec = TaskSpec(name=name, description=description, default=default)

    def decorator(fn: NamedCallable[P, R], /) -> TaskFn[P, R]:
        setattr(fn, MARKER, spec)
        return fn  # pyrefly: ignore[bad-return]

    return decorator(fn) if fn is not None else decorator


@dataclass(frozen=True, slots=True)
class TaskRegistry:
    store: Mapping[TaskId, Task]

    @classmethod
    def from_tasks(cls, *funcs: TaskFn[..., object]) -> TaskRegistry:
        store: dict[TaskId, Task] = {}
        for func in funcs:
            task = Task.from_fn(func)
            if task.id in store:
                raise DuplicateTaskIdError(task.id)
            store[task.id] = task
        return cls(store)

    @classmethod
    def load(cls, file: Path) -> TaskRegistry:
        if not file.is_file():
            raise TaskFileNotFoundError(file)

        spec = importlib.util.spec_from_file_location("__zord_tasks__", file)
        if spec is None or spec.loader is None:
            raise InvalidTaskFileError(file)

        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module

        try:
            spec.loader.exec_module(module)
        except ZordError:
            # We have better error handling implemented for
            # ZordError, so we want to propoagate it up
            # instead of having it swallowed by the catch-all
            # below
            raise

        except (Exception, SystemExit) as source:
            raise InvalidTaskFileError(file) from source

        funcs = [
            func
            for func in vars(module).values()
            if getattr(func, MARKER, None) is not None
        ]
        return cls.from_tasks(*funcs)

    def all(self) -> tuple[Task, ...]:
        return tuple(self.store.values())

    def default(self) -> tuple[Task, ...]:
        return tuple(t for t in self.store.values() if t.default)

    def ids(self) -> tuple[TaskId, ...]:
        return tuple(t.id for t in self.store.values())

    def select(self, names: Sequence[str]) -> tuple[Task, ...]:
        missing: list[str] = []
        invalid: list[str] = []
        ids: list[TaskId] = []
        for n in names:
            id = TaskId.new(n)
            if id is None:
                invalid.append(n)
            elif id not in self.store:
                missing.append(n)
            else:
                ids.append(id)
        if invalid:
            raise InvalidTaskIdError(*invalid)
        if missing:
            raise UndefinedTaskIdError(*missing)
        return tuple(self.store[id] for id in ids)

    def get(self, name: str) -> Task:
        id = TaskId.new(name)
        if id is None:
            raise InvalidTaskIdError(name)
        if id not in self.store:
            raise UndefinedTaskIdError(name)
        return self.store[id]
