"""Expose safe, JSON-compatible tool descriptions to planning backends."""

from __future__ import annotations

from typing import Any

from rava.tools.registry import ToolRegistry


def describe_tools(registry: ToolRegistry) -> list[dict[str, Any]]:
    """Return public tool metadata without exposing handlers or database access."""
    descriptions: list[dict[str, Any]] = []

    for spec in registry.specs():
        parameters: dict[str, Any] = {}

        for name, parameter in spec.parameters.items():
            definition: dict[str, Any] = {"type": parameter.type}

            if parameter.enum is not None:
                definition["enum"] = list(parameter.enum)
            if parameter.minimum is not None:
                definition["minimum"] = parameter.minimum
            if parameter.maximum is not None:
                definition["maximum"] = parameter.maximum
            if parameter.min_length is not None:
                definition["minLength"] = parameter.min_length

            parameters[name] = definition

        descriptions.append({
            "name": spec.name,
            "description": spec.description,
            "domain": spec.domain,
            "side_effect": spec.side_effect.value,
            "parameters": parameters,
            "required": list(spec.required),
        })

    return descriptions
