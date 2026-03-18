"""Tool registry and base tool class for Kutty Code."""

from abc import ABC, abstractmethod
from typing import Any
from enum import Enum


class PermissionLevel(Enum):
    SAFE = "safe"
    ASK = "ask"
    DANGEROUS = "dangerous"


class BaseTool(ABC):
    """Base class for all Kutty Code tools."""

    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def description(self) -> str: ...

    @property
    @abstractmethod
    def input_schema(self) -> dict[str, Any]: ...

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.SAFE

    @abstractmethod
    def execute(self, **kwargs) -> str: ...

    def to_api_schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


class ToolRegistry:
    """Collects and manages tools."""

    def __init__(self):
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool | None:
        return self._tools.get(name)

    def all_schemas(self) -> list[dict[str, Any]]:
        return [t.to_api_schema() for t in self._tools.values()]

    def all_tools(self) -> dict[str, BaseTool]:
        return dict(self._tools)
