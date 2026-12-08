from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from textwrap import dedent

import pytest

from zord import Cmd
from zord.cli import execute, main
from zord.cli.parser import TASKFILE, Command
from zord.registry import TaskRegistry


def textblock(text: str, /, *, end: str = "") -> str:
    """Dedent a triple-quoted text block, trimming outer blank wrapper lines."""
    lines = text.splitlines()
    if lines and not lines[0].strip():
        lines.pop(0)
    if lines and not lines[-1].strip():
        lines.pop()
    return dedent("\n".join(lines)) + end


def python_cmd(code: str, /) -> Cmd:
    """Build a Cmd that executes an inline Python snippet."""
    return Cmd(sys.executable).args("-c", dedent(code))


@dataclass(frozen=True, slots=True)
class CliResult:
    """Captured outcome of invoking Zord's CLI or execute()."""

    code: int
    out: str
    err: str


@dataclass(slots=True)
class Workspace:
    """Temporary project directory for end-to-end CLI tests."""

    root: Path
    monkeypatch: pytest.MonkeyPatch
    capsys: pytest.CaptureFixture[str]

    def write_tasks(self, source: str) -> Path:
        """Write a dedented tasks.py into the workspace root."""
        path = self.root / TASKFILE
        path.write_text(dedent(source), encoding="utf-8")
        return path

    def run(self, *argv: str) -> CliResult:
        """Run zord.cli.main(argv) with cwd set to this workspace."""
        self.monkeypatch.chdir(self.root)
        code = main(argv)
        captured = self.capsys.readouterr()
        return CliResult(code=code, out=captured.out, err=captured.err)

    def execute(
        self,
        cmd: Command,
        registry: TaskRegistry,
        *,
        taskfile: str = TASKFILE,
    ) -> CliResult:
        """Run zord.cli.execute(cmd, registry) and capture stdout/stderr."""
        code = execute(cmd, registry, taskfile=taskfile)
        captured = self.capsys.readouterr()
        return CliResult(code=code, out=captured.out, err=captured.err)
