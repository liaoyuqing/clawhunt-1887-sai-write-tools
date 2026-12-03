"""Tool registry.

A tool registers a JSON schema for the model plus a Python callable that returns
a plain dict. Registration is explicit (import side effect is avoided) so tests
can assert the registry contents without a database.

Two tool kinds exist in this project:

* read_only: the tool only reads and returns data.
* internal_write: the tool changes state inside the platform. Such a tool is
  declared with needs_confirmation=True; the runtime must show a confirmation
  card and only call the tool after the user confirmed.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

KIND_READ_ONLY = "read_only"
KIND_INTERNAL_WRITE = "internal_write"


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., dict]
    kind: str = KIND_READ_ONLY
    needs_confirmation: bool = False
    char_budget: int = 3000
    tags: tuple[str, ...] = field(default_factory=tuple)

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    def descriptor(self) -> dict:
        """Runtime-facing descriptor: the schema plus the write semantics."""
        return {
            "name": self.name,
            "kind": self.kind,
            "needs_confirmation": self.needs_confirmation,
            "description": self.description,
            "parameters": self.parameters,
        }


TOOL_REGISTRY: dict[str, ToolSpec] = {}


def register(spec: ToolSpec) -> ToolSpec:
    if spec.name in TOOL_REGISTRY:
        raise ValueError("duplicate tool name: " + spec.name)
    if spec.kind == KIND_INTERNAL_WRITE and not spec.needs_confirmation:
        raise ValueError("internal_write 工具必须声明 needs_confirmation=True: " + spec.name)
    TOOL_REGISTRY[spec.name] = spec
    return spec


def is_registered(name: str) -> bool:
    return name in TOOL_REGISTRY


def tool_schemas() -> list[dict]:
    return [spec.schema() for spec in TOOL_REGISTRY.values()]


def tool_descriptors() -> list[dict]:
    return [spec.descriptor() for spec in TOOL_REGISTRY.values()]


def get_tool(name: str) -> ToolSpec | None:
    return TOOL_REGISTRY.get(name)
