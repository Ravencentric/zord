from __future__ import annotations

from pathlib import Path
from typing import Literal

import pytest

from zord.annotation import IntLiteralType, ScalarType, StringLiteralType, Untyped
from zord.errors import (
    BooleanOptionConflictError,
    MissingDefaultError,
    MixedVariadicSignatureError,
    PositionalBoolError,
    ReservedOptionError,
    SignatureInspectionError,
    UnsupportedAnnotationError,
    VarKeywordError,
)
from zord.model import TaskId
from zord.signature import FixedSignature, Parameter, VariadicSignature, signature


def _raise_system_exit() -> object:
    raise SystemExit(0)


def test_empty_signature_has_no_parameters() -> None:
    def f() -> None: ...

    assert signature(f, id=TaskId("f")) == FixedSignature([])


def test_positional_parameter_captures_name_type_and_default() -> None:
    def f(count: int = 1) -> None: ...

    assert signature(f, id=TaskId("f")) == FixedSignature(
        [Parameter(name="count", type=ScalarType(int), default=1, is_keyword=False)]
    )


def test_positional_only_parameter_maps_to_positional() -> None:
    def f(target: Path = Path("src"), /) -> None: ...

    assert signature(f, id=TaskId("f")) == FixedSignature(
        [
            Parameter(
                name="target",
                type=ScalarType(Path),
                default=Path("src"),
                is_keyword=False,
            )
        ]
    )


def test_keyword_only_parameters_support_scalars_and_literals() -> None:
    def f(
        *,
        env: Literal["dev", "prod"] = "dev",
        level: Literal[1, 2] = 1,
        loud: bool = False,
    ) -> None: ...

    assert signature(f, id=TaskId("f")) == FixedSignature(
        [
            Parameter(
                name="env",
                type=StringLiteralType(("dev", "prod")),
                default="dev",
                is_keyword=True,
            ),
            Parameter(
                name="level",
                type=IntLiteralType((1, 2)),
                default=1,
                is_keyword=True,
            ),
            Parameter(
                name="loud",
                type=ScalarType(bool),
                default=False,
                is_keyword=True,
            ),
        ]
    )


def test_positional_help_parameter_is_allowed() -> None:
    def f(help: str = "") -> None: ...

    assert signature(f, id=TaskId("f")) == FixedSignature(
        [Parameter(name="help", type=ScalarType(str), default="", is_keyword=False)]
    )


def test_variadic_positional_signature_without_kwargs() -> None:
    def f(*items: int) -> None: ...

    assert signature(f, id=TaskId("f")) == VariadicSignature(
        name="items",
        type=ScalarType(int),
        kwargs=[],
    )


def test_variadic_unannotated_signature_uses_untyped() -> None:
    def f(*items: object) -> None: ...

    assert signature(f, id=TaskId("f")) == VariadicSignature(
        name="items",
        type=Untyped(),
        kwargs=[],
    )


def test_variadic_positional_with_keyword_options() -> None:
    def f(*paths: Path, retries: int = 2, force: bool = False) -> None: ...

    assert signature(f, id=TaskId("f")) == VariadicSignature(
        name="paths",
        type=ScalarType(Path),
        kwargs=[
            Parameter(name="retries", type=ScalarType(int), default=2, is_keyword=True),
            Parameter(
                name="force", type=ScalarType(bool), default=False, is_keyword=True
            ),
        ],
    )


def test_variadic_rejects_literal_annotation() -> None:
    def f(*modes: Literal["a", "b"]) -> None: ...

    with pytest.raises(UnsupportedAnnotationError) as excinfo:
        signature(f, id=TaskId("f"))

    assert excinfo.value.id == "f"
    assert excinfo.value.param == "modes"
    assert excinfo.value.annotation == Literal["a", "b"]


def test_variadic_mixed_with_leading_positional_is_rejected() -> None:
    def f(first: int = 0, *rest: int) -> None: ...

    with pytest.raises(MixedVariadicSignatureError) as excinfo:
        signature(f, id=TaskId("f"))

    assert excinfo.value.id == "f"
    assert excinfo.value.param == "rest"


def test_var_keyword_in_fixed_signature_is_rejected() -> None:
    def f(**options: str) -> None: ...

    with pytest.raises(VarKeywordError) as excinfo:
        signature(f, id=TaskId("f"))

    assert excinfo.value.id == "f"
    assert excinfo.value.param == "options"


def test_var_keyword_in_variadic_signature_is_rejected() -> None:
    def f(*items: str, **options: str) -> None: ...

    with pytest.raises(VarKeywordError) as excinfo:
        signature(f, id=TaskId("f"))

    assert excinfo.value.id == "f"
    assert excinfo.value.param == "options"


def test_missing_default_in_fixed_signature_is_rejected() -> None:
    def f(target: str) -> None: ...

    with pytest.raises(MissingDefaultError) as excinfo:
        signature(f, id=TaskId("f"))

    assert excinfo.value.id == "f"
    assert excinfo.value.param == "target"


def test_missing_default_in_variadic_kwarg_is_rejected() -> None:
    def f(*items: str, target: str) -> None: ...

    with pytest.raises(MissingDefaultError) as excinfo:
        signature(f, id=TaskId("f"))

    assert excinfo.value.id == "f"
    assert excinfo.value.param == "target"


def test_positional_bool_parameter_is_rejected() -> None:
    def f(loud: bool = False) -> None: ...

    with pytest.raises(PositionalBoolError) as excinfo:
        signature(f, id=TaskId("f"))

    assert excinfo.value.id == "f"
    assert excinfo.value.param == "loud"


def test_unsupported_parameter_annotation_is_rejected() -> None:
    def f(items: list[str] | None = None) -> None: ...

    with pytest.raises(UnsupportedAnnotationError) as excinfo:
        signature(f, id=TaskId("f"))

    assert excinfo.value.id == "f"
    assert excinfo.value.param == "items"
    assert excinfo.value.annotation == list[str] | None


def test_reserved_help_keyword_option_is_rejected() -> None:
    def f(*, help: str = "") -> None: ...

    with pytest.raises(ReservedOptionError) as excinfo:
        signature(f, id=TaskId("f"))

    assert excinfo.value.id == "f"
    assert excinfo.value.param == "help"
    assert excinfo.value.option == "--help"


def test_boolean_no_prefix_collision_is_rejected() -> None:
    def f(*args: str, force: bool = False, no_force: str = "") -> None: ...

    with pytest.raises(BooleanOptionConflictError) as excinfo:
        signature(f, id=TaskId("f"))

    assert excinfo.value.id == "f"
    assert excinfo.value.param == "force"
    assert excinfo.value.conflict == "no_force"
    assert excinfo.value.option == "--no-force"


def test_signature_inspection_wraps_system_exit() -> None:
    def f(value: _raise_system_exit() = None) -> None: ...  # pyrefly: ignore[invalid-annotation]

    with pytest.raises(SignatureInspectionError) as excinfo:
        signature(f, id=TaskId("f"))

    assert excinfo.value.id == "f"
    assert isinstance(excinfo.value.source, SystemExit)
    assert excinfo.value.source.code == 0
