from __future__ import annotations

import linecache
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.helpers import Workspace
from zord import console


@pytest.fixture(autouse=True)
def _isolate_process_state(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Keep tests deterministic and independent of host shell or prior tests."""
    for var in ("ANSI_COLORS_DISABLED", "NO_COLOR", "FORCE_COLOR", "TERM"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("COLUMNS", "80")

    console.can_colorize.cache_clear()
    sys.modules.pop("__zord_tasks__", None)
    try:
        yield
    finally:
        console.can_colorize.cache_clear()
        sys.modules.pop("__zord_tasks__", None)
        linecache.clearcache()


@pytest.fixture
def workspace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> Workspace:
    return Workspace(root=tmp_path, monkeypatch=monkeypatch, capsys=capsys)
