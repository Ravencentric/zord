from __future__ import annotations

import io
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from tests.helpers import textblock
from zord import task
from zord.cli.fmt import (
    SourceLocation,
    cmderr,
    format_list,
    format_report,
    location_of,
    relpath,
    show,
    width,
)
from zord.errors import ZordError
from zord.model import Task


def _loc(
    source: str,
    *,
    filename: str = "tasks.py",
    lineno: int = 1,
    start: int | None = None,
    end: int | None = None,
    function: str | None = None,
) -> SourceLocation:
    return SourceLocation(
        filename=filename,
        lineno=lineno,
        source=source,
        start=start,
        end=end,
        function=function,
    )


def _chained(*causes: BaseException) -> ZordError:
    error = ZordError("task failed")
    current: BaseException = error
    for cause in causes:
        current.__cause__ = cause
        current = cause
    return error


def _task(
    name: str,
    *,
    description: str | None = None,
    default: bool = False,
) -> Task:
    @task(name=name, description=description, default=default)
    def fn() -> None: ...

    return Task.from_fn(fn)


def test_width() -> None:
    assert width("hello") == 5
    assert width("\tx") == 9
    assert width("界") == 2
    assert width("e\u0301") == 1


def test_relpath_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fail(_path: str) -> str:
        raise ValueError("path is on different mount")

    monkeypatch.setattr(os.path, "relpath", _fail)

    assert relpath("Z:\\other\\tasks.py") == "Z:\\other\\tasks.py"


def test_source_location_span() -> None:
    loc = _loc(
        '        raise RuntimeError("boom")\n',
        lineno=11,
        start=8,
        end=34,
        function="deploy",
    )

    assert loc.render(color=False) == textblock("""
          --> tasks.py:11:9
           |
        11 |         raise RuntimeError("boom")
           |         ^^^^^^^^^^^^^^^^^^^^^^^^^^ in deploy()
    """)


def test_source_location_point() -> None:
    loc = _loc("def broken(:\n", start=11)

    assert loc.render(color=False) == textblock("""
         --> tasks.py:1:12
          |
        1 | def broken(:
          |            ^
    """)


def test_source_location_no_column() -> None:
    loc = _loc("    boom()\n", lineno=4, function="run")

    assert loc.render(color=False) == textblock("""
         --> tasks.py:4 in run()
          |
        4 |     boom()
    """)


def test_source_location_blank_line() -> None:
    assert _loc("   \n", start=0, end=1).render(color=False) == ""


def test_source_location_unicode_alignment() -> None:
    loc = _loc("\t🚀 boom()\n", lineno=5, start=3, end=9, function="fail")

    assert loc.render(color=False) == textblock("""
         --> tasks.py:5:4
          |
        5 |         🚀 boom()
          |            ^^^^^^ in fail()
    """)


def test_location_of_syntax_error() -> None:
    try:
        compile("def broken(:\n", "broken.py", "exec")
    except SyntaxError as exc:
        loc = location_of(exc)
    else:
        pytest.fail("expected SyntaxError")

    assert loc == _loc("def broken(:\n", filename="broken.py", start=11, end=12)


def test_location_of_unraised() -> None:
    assert location_of(ValueError("never raised")) is None


@pytest.mark.parametrize(
    ("returncode", "command", "expected"),
    [
        (7, [Path("/usr/bin/pytest"), "-q"], "pytest exited with code 7"),
        (2, "pytest -q && echo done", "command exited with code 2"),
        (-int(signal.SIGINT), ["tool"], "tool terminated by SIGINT"),
        (-999, ["tool"], "tool terminated by signal 999"),
    ],
    ids=["exit-code", "shell-string", "signal", "unknown-signal"],
)
def test_cmderr(
    returncode: int,
    command: str | list[str | Path],
    expected: str,
) -> None:
    assert cmderr(subprocess.CalledProcessError(returncode, command)) == expected


def test_cmderr_broken_pathlike() -> None:
    class BrokenPath:
        def __fspath__(self) -> str:
            raise FileNotFoundError("gone")

    err = subprocess.CalledProcessError(7, [BrokenPath()])

    assert cmderr(err) == "command exited with code 7"


def test_format_report_no_causes() -> None:
    assert format_report(_chained(), color=False) == ""


def test_format_report_chain() -> None:
    error = _chained(
        RuntimeError("upload failed"),
        ConnectionError("connection refused"),
    )

    assert format_report(error, color=False) == textblock("""
        caused by:
            0: RuntimeError: upload failed

            1: ConnectionError: connection refused
    """)


def test_format_report_stderr_text() -> None:
    error = _chained(
        subprocess.CalledProcessError(
            7,
            ["ruff", "check"],
            stderr="missing configuration\n\ncheck the settings\n",
        )
    )

    assert format_report(error, color=False) == textblock("""
        caused by:
            0: ruff exited with code 7

             --> stderr
              |
              | missing configuration
              |
              | check the settings
    """)


def test_format_report_stderr_invalid_utf8() -> None:
    error = _chained(
        subprocess.CalledProcessError(8, ["tool"], stderr=b"bad byte: \xff\n")
    )

    assert format_report(error, color=False) == textblock("""
        caused by:
            0: tool exited with code 8

             --> stderr
              |
              | bad byte: \ufffd
    """)


def test_format_list_empty() -> None:
    assert format_list((), "tasks.py", color=False) == "── tasks.py: 0 tasks"


def test_format_list_alignment_and_descriptions() -> None:
    tasks = (
        _task("lint", description="Check code.", default=True),
        _task("sum"),
        _task("deploy", description="Deploy app.\n\nUpload the release."),
    )

    assert format_list(tasks, "tasks.py", color=False) == textblock("""
        ── tasks.py: 3 tasks (* = default)

          * lint     Check code.
            sum
            deploy   Deploy app.
    """)


def test_format_list_literal_brackets() -> None:
    output = format_list(
        (_task("lint", description="Check [red]tags[/] literally."),),
        "tasks.py",
        color=False,
    )

    assert "Check [red]tags[/] literally." in output


def test_show_ascii_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    buffer = io.BytesIO()
    stream = io.TextIOWrapper(buffer, encoding="ascii", newline="\n")
    monkeypatch.setattr(sys, "stdout", stream)

    show((), "tasks.py")
    stream.flush()

    assert buffer.getvalue().decode("ascii") == "-- tasks.py: 0 tasks\n"
