from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Generator, Iterable, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from string.templatelib import Interpolation, Template, convert
from types import MappingProxyType, NotImplementedType
from typing import Any, final, overload, override

from . import console

type StrOrPath = str | os.PathLike[str]


@final
@dataclass(frozen=True, slots=True)
class Executable(os.PathLike[str]):
    """An absolute path to an existing executable file, preserving symlinks."""

    inner: str

    @property
    def name(self) -> str:
        name = os.path.basename(self.inner)
        if os.name == "nt":
            stem, extension = os.path.splitext(name)
            if extension.casefold() in {
                ".bat",
                ".cmd",
                ".com",
                ".cpl",
                ".exe",
                ".js",
                ".jse",
                ".msc",
                ".vbe",
                ".vbs",
                ".wsf",
                ".wsh",
            }:
                return stem
        return name

    @classmethod
    def parse(cls, value: StrOrPath, /) -> Executable:
        # NOTE: never call os.path.realpath() here
        # because we want to preserve symlinks
        program = os.fspath(value)

        if not program:
            raise ValueError("executable cannot be empty")

        if os.path.isabs(program):
            if not os.path.isfile(program):
                raise ValueError(f"executable must be an existing file: {program!r}")
            return cls(os.path.abspath(program))

        if program in (".", "..") or os.path.basename(program) != program:
            raise ValueError(
                f"executable must be an absolute path or bare name: {program!r}"
            )

        if found := shutil.which(program):
            return cls(os.path.abspath(found))

        raise FileNotFoundError(program)

    @override
    def __fspath__(self) -> str:
        return self.inner

    @override
    def __str__(self) -> str:
        return self.inner


@final
@dataclass(frozen=True, slots=True)
class Arguments:
    inner: tuple[str, ...] = ()

    @classmethod
    def parse(cls, args: Sequence[StrOrPath | Template] = (), /) -> Arguments:
        match args:
            case []:
                return cls()
            case [Template() as template]:
                return cls.from_template(template)
            case _:
                seq: list[str] = []

                for arg in args:
                    if isinstance(arg, Template):
                        raise TypeError(
                            "a t-string cannot be mixed with other arguments"
                        )

                    seq.append(os.fspath(arg))

                return cls(tuple(seq))

    def concat(self, args: Sequence[StrOrPath | Template], /) -> Arguments:
        other = Arguments.parse(args)
        return Arguments(self.inner + other.inner)

    @classmethod
    def from_template(cls, template: Template) -> Arguments:
        parts: list[str] = []

        for item in template:
            match item:
                case str():
                    parts.append(item)

                case Interpolation(value, _, conversion, format_spec):
                    if isinstance(value, os.PathLike):
                        # Interpolated values may implement either PathLike[str] or PathLike[bytes].
                        value = os.fspath(value)  # pyrefly: ignore[unknown-variable-type]
                    value = convert(value, conversion)
                    value = format(value, format_spec)
                    parts.append(shlex.quote(value))

        return cls(tuple(shlex.split("".join(parts))))


@final
@dataclass(frozen=True, slots=True)
class Environment:
    inner: frozenset[tuple[str, str]] = frozenset()

    @classmethod
    def parse(cls, overrides: Mapping[str, str], /) -> Environment:
        if os.name == "nt":
            # Environment keys on Windows are case-insensitive
            # but conventionally upper case
            overrides = {name.upper(): value for name, value in overrides.items()}
        return cls(frozenset(overrides.items()))

    def merge(self, overrides: Mapping[str, str], /) -> Environment:
        incoming = Environment.parse(overrides)
        environment = {**dict(self.inner), **dict(incoming.inner)}
        return Environment(frozenset(environment.items()))

    def inherit(self) -> Mapping[str, str]:
        return {**os.environ, **dict(self.inner)}


@final
@dataclass(frozen=True, slots=True)
class Run:
    """The executable, arguments, and exit status of a completed command."""

    executable: str
    args: tuple[str, ...]
    returncode: int


@final
@dataclass(frozen=True, slots=True)
class Capture:
    """A completed command with captured stdout and stderr."""

    executable: str
    args: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str


@final
@dataclass(frozen=True, slots=True)
class CommandSpec:
    """Read-only view of a command's resolved configuration."""

    executable: Executable
    args: tuple[str, ...]
    cwd: Path | None
    env: Mapping[str, str]
    check: bool


@final
@dataclass(frozen=True, slots=True)
class State:
    """The parsed configuration of a command."""

    executable: Executable
    args: Arguments = Arguments()
    cwd: Path | None = None
    env: Environment = Environment()
    check: bool = True


@final
@dataclass(frozen=True, slots=True, init=False)
class Cmd:
    # Initialized through object.__setattr__ because the command is frozen.
    # TODO: Remove the ignore after upgrading to a release with the upstream fix.
    # https://github.com/pyrefly-org/pyrefly/issues/5326
    inner: State  # pyrefly: ignore[uninitialized-instance-variable]

    def __init__(self, executable: StrOrPath, /) -> None:
        object.__setattr__(self, "inner", State(Executable.parse(executable)))

    @property
    def argv(self) -> tuple[str, ...]:
        """The full argument vector starting with the resolved executable path."""
        state = self.inner
        return (state.executable.inner, *state.args.inner)

    @property
    def spec(self) -> CommandSpec:
        """Read-only snapshot of this command's resolved configuration."""
        state = self.inner
        return CommandSpec(
            executable=state.executable,
            args=state.args.inner,
            cwd=state.cwd,
            env=MappingProxyType(dict(sorted(state.env.inner))),
            check=state.check,
        )

    @override
    def __repr__(self) -> str:
        state = self.inner
        return (
            f"<Cmd(executable={state.executable!r}, args={state.args.inner!r}, "
            f"cwd={state.cwd!r}, env={dict(sorted(state.env.inner))!r}, check={state.check!r})>"
        )

    @overload
    def args(self, args: Template, /) -> Cmd: ...

    @overload
    def args(self, *args: StrOrPath) -> Cmd: ...

    def args(self, *args: StrOrPath | Template) -> Cmd:
        return command(self, args=self.inner.args.concat(args))

    @overload
    def args_if(self, condition: bool, args: Template, /) -> Cmd: ...

    @overload
    def args_if(self, condition: bool, /, *args: StrOrPath) -> Cmd: ...

    def args_if(self, condition: bool, /, *args: StrOrPath | Template) -> Cmd:
        if not condition:
            return self
        return command(self, args=self.inner.args.concat(args))

    def __add__(
        self, args: Template | StrOrPath | Iterable[StrOrPath], /
    ) -> Cmd | NotImplementedType:
        if isinstance(args, (Template, str, os.PathLike)):
            return self.args(args)
        if isinstance(args, Iterable):
            return self.args(*args)
        return NotImplemented

    def cwd(self, path: StrOrPath | None, /) -> Cmd:
        return command(self, cwd=Path(path) if path is not None else None)

    def env(self, overrides: Mapping[str, str], /) -> Cmd:
        return command(self, env=self.inner.env.merge(overrides))

    def check(self, enabled: bool, /) -> Cmd:
        return command(self, check=enabled)

    def run(self) -> Run:
        state = self.inner
        sys.stdout.flush()
        preview = console.command(state.executable.name, *state.args.inner)
        console.stderr(f"\n{preview}", markup=False)
        completed = subprocess.run(
            (state.executable, *state.args.inner),
            cwd=state.cwd,
            env=state.env.inherit(),
            check=state.check,
            shell=False,
        )

        return Run(state.executable.inner, state.args.inner, completed.returncode)

    def capture(self) -> Capture:
        state = self.inner
        sys.stdout.flush()
        preview = console.command(state.executable.name, *state.args.inner)
        console.stderr(f"\n{preview}", end="  ", markup=False)
        try:
            completed = subprocess.run(
                (state.executable, *state.args.inner),
                cwd=state.cwd,
                env=state.env.inherit(),
                capture_output=True,
                encoding="utf-8",
                check=False,
                shell=False,
            )
        except BaseException:
            console.stderr("")
            raise

        console.stderr(console.status(completed.returncode), markup=False)
        if state.check:
            completed.check_returncode()

        return Capture(
            state.executable.inner,
            state.args.inner,
            completed.returncode,
            completed.stdout,
            completed.stderr,
        )

    def stdout(self) -> str:
        return self.capture().stdout.strip()


def command(source: Cmd, /, **changes: Any) -> Cmd:
    result = object.__new__(Cmd)
    object.__setattr__(result, "inner", replace(source.inner, **changes))
    return result


@contextmanager
def popen(cmd: Cmd, /) -> Generator[subprocess.Popen[str]]:
    state = cmd.inner
    with subprocess.Popen(
        (state.executable, *state.args.inner),
        cwd=state.cwd,
        env=state.env.inherit(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
        shell=False,
    ) as child:
        try:
            yield child
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()


def capture(cmd: Cmd, child: subprocess.Popen[str], /) -> Capture:
    stdout, stderr = child.communicate()
    returncode = child.returncode
    assert returncode is not None
    state = cmd.inner
    return Capture(state.executable.inner, state.args.inner, returncode, stdout, stderr)


def parallel(*cmds: Cmd) -> tuple[Capture, ...]:
    """Run independent commands and return their captured results in input order."""
    results: list[Capture] = []
    with ExitStack() as stack:
        children = [stack.enter_context(popen(cmd)) for cmd in cmds]
        for cmd, child in zip(cmds, children, strict=True):
            result = capture(cmd, child)
            results.append(result)
            sys.stdout.flush()
            preview = console.command(cmd.inner.executable.name, *result.args)
            status = console.status(result.returncode)
            console.stderr(f"\n{preview}  {status}", markup=False)

    for cmd, result in zip(cmds, results, strict=True):
        if cmd.inner.check and result.returncode:
            raise subprocess.CalledProcessError(
                result.returncode,
                (cmd.inner.executable, *result.args),
                output=result.stdout,
                stderr=result.stderr,
            )

    return tuple(results)
