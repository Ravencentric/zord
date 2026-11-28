from __future__ import annotations

import os
import sys

import pytest

from zord import console
from zord.console import Style


class _TtyStream:
    def __init__(self, *, tty: bool) -> None:
        self._tty = tty

    def fileno(self) -> int:
        raise OSError("no file descriptor")

    def isatty(self) -> bool:
        return self._tty


def test_can_colorize_disabled_by_ansi_colors_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANSI_COLORS_DISABLED", "1")
    monkeypatch.setenv("FORCE_COLOR", "1")

    assert console.can_colorize() is False


def test_can_colorize_disabled_by_no_color(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("FORCE_COLOR", "1")

    assert console.can_colorize() is False


def test_can_colorize_enabled_by_force_color(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FORCE_COLOR", "1")
    monkeypatch.setenv("TERM", "dumb")

    assert console.can_colorize() is True


def test_can_colorize_disabled_for_dumb_terminal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TERM", "dumb")
    monkeypatch.setattr(sys, "stdout", _TtyStream(tty=True))
    monkeypatch.setattr(sys, "stderr", _TtyStream(tty=True))

    assert console.can_colorize() is False


def test_can_colorize_falls_back_to_isatty_when_fileno_raises_oserror(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "stdout", _TtyStream(tty=True))
    monkeypatch.setattr(sys, "stderr", _TtyStream(tty=True))

    assert console.can_colorize() is True


def test_can_colorize_requires_both_streams_to_be_ttys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "stdout", _TtyStream(tty=True))
    monkeypatch.setattr(sys, "stderr", _TtyStream(tty=False))

    assert console.can_colorize() is False


def test_render_strips_markers_when_color_disabled() -> None:
    text = "[cyan]cyan[/] [red]red[/] [dim]dim[/] normal"

    assert console.render(text, color=False) == "cyan red dim normal"


def test_render_applies_ansi_codes_when_color_enabled() -> None:
    text = "[cyan]cyan[/] [red]red[/] [dim]dim[/] normal"

    assert console.render(text, color=True) == (
        f"{Style.CYAN}cyan{Style.RESET} "
        f"{Style.RED}red{Style.RESET} "
        f"{Style.DIM}dim{Style.RESET} "
        "normal"
    )


def test_heading_formats_plain_and_colored() -> None:
    assert console.heading("check", color=False) == "── check"
    assert console.heading("check", color=True) == (
        f"{Style.DIM}──{Style.RESET} {Style.CYAN}check{Style.RESET}"
    )


def test_status_formats_zero_and_nonzero_exit_codes() -> None:
    assert console.status(0, color=False) == "✓ (captured)"
    assert console.status(0, color=True) == (
        f"{Style.GREEN}✓{Style.RESET} {Style.DIM}(captured){Style.RESET}"
    )
    assert console.status(7, color=False) == "✗ (exit 7)"
    assert console.status(7, color=True) == (
        f"{Style.RED}✗{Style.RESET} {Style.DIM}(exit 7){Style.RESET}"
    )


def test_command_preview_without_args() -> None:
    assert console.command("pytest", color=False) == "$ pytest"
    assert console.command("pytest", color=True) == (
        f"{Style.YELLOW}${Style.RESET} {Style.MAGENTA}pytest{Style.RESET}"
    )


def test_command_preview_sanitizes_multiline_and_control_chars() -> None:
    assert console.command("tool", "first\nsecond", "a\tb", color=False) == (
        r"$ tool first... a\tb"
    )


@pytest.mark.skipif(os.name != "nt", reason="Windows cmdline quoting")
def test_command_preview_quotes_for_windows() -> None:
    assert console.command("my tool", "[red]", color=True) == (
        f'{Style.YELLOW}${Style.RESET} {Style.MAGENTA}"my tool"{Style.RESET} [red]'
    )


@pytest.mark.skipif(os.name == "nt", reason="POSIX shlex quoting")
def test_command_preview_quotes_for_posix() -> None:
    assert console.command("my tool", "[red]", color=True) == (
        f"{Style.YELLOW}${Style.RESET} {Style.MAGENTA}'my tool'{Style.RESET} '[red]'"
    )


def test_stdout_and_stderr_respect_markup_and_end(
    capsys: pytest.CaptureFixture[str],
) -> None:
    console.stdout("[cyan]rendered[/]")
    console.stdout("[cyan]literal[/]", markup=False)
    console.stderr("[red]literal[/]", end="  ", markup=False)
    console.stderr("[cyan]rendered[/]")

    captured = capsys.readouterr()
    assert captured.out == "rendered\n[cyan]literal[/]\n"
    assert captured.err == "[red]literal[/]  rendered\n"
