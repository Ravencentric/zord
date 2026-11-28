from __future__ import annotations

import inspect
from pathlib import Path
from typing import Any, Literal

import pytest

from zord.annotation import (
    IntLiteralType,
    Scalar,
    ScalarType,
    StringLiteralType,
    Untyped,
    parse,
)


@pytest.mark.parametrize(
    "annotation",
    [inspect.Parameter.empty, object, Any],
    ids=["empty", "object", "Any"],
)
def test_unannotated_markers_parse_as_untyped(annotation: object) -> None:
    assert parse(annotation) == Untyped()


@pytest.mark.parametrize(
    "scalar",
    [int, float, str, bool, Path],
    ids=["int", "float", "str", "bool", "Path"],
)
def test_supported_scalars_parse_as_scalar_type(scalar: type[Scalar]) -> None:
    assert parse(scalar) == ScalarType(scalar)


def test_string_literal_parses_all_choices() -> None:
    assert parse(Literal["dev", "prod"]) == StringLiteralType(("dev", "prod"))


def test_int_literal_parses_all_choices() -> None:
    assert parse(Literal[1, 2, 3]) == IntLiteralType((1, 2, 3))


@pytest.mark.parametrize(
    "annotation",
    [Literal[1, "two"], Literal[True]],
    ids=["mixed-int-str", "bool-literal"],
)
def test_unsupported_literals_return_none(annotation: object) -> None:
    assert parse(annotation) is None


@pytest.mark.parametrize(
    "annotation",
    [list[int], str | None, bytes],
    ids=["container", "union", "bytes"],
)
def test_unsupported_types_return_none(annotation: object) -> None:
    assert parse(annotation) is None
