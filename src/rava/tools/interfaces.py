"""Typed tool specifications, argument validation, and structured results."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Any


class SideEffect(str, Enum):
    """Whether a tool only inspects the sandbox or may change it."""

    READ_ONLY = "read_only"
    STATE_CHANGING = "state_changing"


class ArgumentValidationError(ValueError):
    """Raised when tool arguments fail schema checks before any DB access."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class ParameterSpec:
    """JSON-schema-like constraint for a single argument."""

    type: str
    enum: tuple[Any, ...] | None = None
    minimum: int | float | None = None
    maximum: int | float | None = None
    min_length: int | None = None


@dataclass(frozen=True)
class ToolSpec:
    """Public description of a registered sandbox tool."""

    name: str
    description: str
    domain: str
    side_effect: SideEffect
    parameters: Mapping[str, ParameterSpec]
    required: tuple[str, ...] = ()


@dataclass
class ToolResult:
    """Structured outcome of a registry invocation. Never a raw exception leak."""

    ok: bool
    tool_name: str
    data: Any = None
    error_code: str | None = None
    error_message: str | None = None
    side_effect: SideEffect | None = None

    @classmethod
    def success(
        cls,
        tool_name: str,
        data: Any,
        side_effect: SideEffect,
    ) -> ToolResult:
        return cls(
            ok=True,
            tool_name=tool_name,
            data=data,
            side_effect=side_effect,
        )

    @classmethod
    def failure(
        cls,
        tool_name: str,
        error_code: str,
        error_message: str,
        side_effect: SideEffect | None = None,
    ) -> ToolResult:
        return cls(
            ok=False,
            tool_name=tool_name,
            error_code=error_code,
            error_message=error_message,
            side_effect=side_effect,
        )


def validate_arguments(
    spec: ToolSpec,
    arguments: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Validate and copy arguments. Does not open the database."""
    raw = dict(arguments or {})
    extra = sorted(set(raw) - set(spec.parameters))
    if extra:
        raise ArgumentValidationError(f"Unexpected arguments: {', '.join(extra)}")
    missing = [name for name in spec.required if name not in raw]
    if missing:
        raise ArgumentValidationError(
            f"Missing required arguments: {', '.join(missing)}"
        )
    validated: dict[str, Any] = {}
    for name, value in raw.items():
        validated[name] = _coerce_parameter(name, value, spec.parameters[name])
    return validated


def _coerce_parameter(name: str, value: Any, parameter: ParameterSpec) -> Any:
    expected = parameter.type
    if expected == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ArgumentValidationError(f"{name} must be an integer")
        _check_bounds(name, value, parameter)
        return value
    if expected == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ArgumentValidationError(f"{name} must be a number")
        _check_bounds(name, float(value), parameter)
        return value
    if expected == "string":
        if not isinstance(value, str):
            raise ArgumentValidationError(f"{name} must be a string")
        if parameter.min_length is not None and len(value) < parameter.min_length:
            raise ArgumentValidationError(
                f"{name} must be at least {parameter.min_length} characters"
            )
        if parameter.enum is not None and value not in parameter.enum:
            raise ArgumentValidationError(
                f"{name} must be one of {list(parameter.enum)}"
            )
        return value
    raise ArgumentValidationError(f"{name} has unsupported parameter type {expected}")


def _check_bounds(name: str, value: int | float, parameter: ParameterSpec) -> None:
    if parameter.minimum is not None and value < parameter.minimum:
        raise ArgumentValidationError(f"{name} must be >= {parameter.minimum}")
    if parameter.maximum is not None and value > parameter.maximum:
        raise ArgumentValidationError(f"{name} must be <= {parameter.maximum}")
    if parameter.enum is not None and value not in parameter.enum:
        raise ArgumentValidationError(f"{name} must be one of {list(parameter.enum)}")
