from __future__ import annotations

import pytest

from zord import env

VAR = "ZORD_UNIT_TEST_ENV"


def test_get_returns_none_when_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(VAR, raising=False)

    assert env.get(VAR) is None


def test_get_returns_default_when_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(VAR, raising=False)

    assert env.get(VAR, default="fallback") == "fallback"


def test_get_preserves_whitespace_and_empty_string(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(VAR, "  value  ")
    assert env.get(VAR, default="fallback") == "  value  "

    monkeypatch.setenv(VAR, "")
    assert env.get(VAR, default="fallback") == ""


def test_has_distinguishes_missing_from_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(VAR, raising=False)
    assert env.has(VAR) is False

    monkeypatch.setenv(VAR, "")
    assert env.has(VAR) is True


def test_flag_uses_default_when_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(VAR, raising=False)

    assert env.flag(VAR) is False
    assert env.flag(VAR, default=True) is True


@pytest.mark.parametrize("raw", ["1", "true", " TRUE ", "Yes", "on"])
def test_flag_parses_truthy_values(
    raw: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(VAR, raw)

    assert env.flag(VAR, default=False) is True


@pytest.mark.parametrize("raw", ["0", "false", " FALSE ", "No", "off"])
def test_flag_parses_falsy_values(
    raw: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(VAR, raw)

    assert env.flag(VAR, default=True) is False


@pytest.mark.parametrize("raw", ["", "   ", "maybe"])
def test_flag_rejects_invalid_values(
    raw: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(VAR, raw)

    with pytest.raises(ValueError, match=VAR):
        env.flag(VAR, default=True)
