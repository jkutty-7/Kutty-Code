"""TodoWrite tool for Kutty Code.

Gives Claude a structured task list it can create and update throughout a session.
The store is a module-level singleton so both the main agent and subagents share it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .registry import BaseTool, PermissionLevel

# ---------------------------------------------------------------------------
# Shared in-session store
# ---------------------------------------------------------------------------

@dataclass
class TodoItem:
    id: str
    content: str
    status: Literal["pending", "in_progress", "completed"] = "pending"
    priority: Literal["high", "medium", "low"] = "medium"


class TodoStore:
    """Module-level singleton holding the current session's todo list."""

    def __init__(self):
        self._items: list[TodoItem] = []

    def replace(self, items: list[TodoItem]) -> None:
        self._items = items

    def all(self) -> list[TodoItem]:
        return list(self._items)

    def is_empty(self) -> bool:
        return len(self._items) == 0


# Single shared instance — imported everywhere
TODO_STORE = TodoStore()


# ---------------------------------------------------------------------------
# TodoWrite tool
# ---------------------------------------------------------------------------

class TodoWriteTool(BaseTool):
    """Tool that lets Claude create and update a structured task list."""

    @property
    def name(self) -> str:
        return "todo_write"

    @property
    def description(self) -> str:
        return (
            "Create or update the task list for the current session. "
            "Call this at the start of any multi-step task to lay out what you plan to do, "
            "then call it again to mark tasks as in_progress or completed as you work. "
            "The full list is replaced on every call — include ALL tasks, not just changes. "
            "Each item must have: id (string), content (string), "
            "status ('pending' | 'in_progress' | 'completed'), "
            "priority ('high' | 'medium' | 'low')."
        )

    @property
    def input_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "todos": {
                    "type": "array",
                    "description": "The complete, updated task list. Replaces the previous list.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id":       {"type": "string", "description": "Short unique ID, e.g. '1', '2a'"},
                            "content":  {"type": "string", "description": "What needs to be done"},
                            "status":   {
                                "type": "string",
                                "enum": ["pending", "in_progress", "completed"],
                            },
                            "priority": {
                                "type": "string",
                                "enum": ["high", "medium", "low"],
                            },
                        },
                        "required": ["id", "content", "status", "priority"],
                    },
                },
            },
            "required": ["todos"],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.SAFE

    def execute(self, todos: list[dict], **_) -> str:
        items = []
        for raw in todos:
            items.append(TodoItem(
                id=str(raw.get("id", "")),
                content=str(raw.get("content", "")),
                status=raw.get("status", "pending"),
                priority=raw.get("priority", "medium"),
            ))

        TODO_STORE.replace(items)

        total     = len(items)
        done      = sum(1 for t in items if t.status == "completed")
        in_prog   = sum(1 for t in items if t.status == "in_progress")
        pending   = sum(1 for t in items if t.status == "pending")

        return (
            f"Todo list updated: {total} task(s) — "
            f"{done} completed, {in_prog} in progress, {pending} pending."
        )


# ---------------------------------------------------------------------------
# TodoRead tool (optional — lets Claude inspect the list)
# ---------------------------------------------------------------------------

class TodoReadTool(BaseTool):
    """Lets Claude read the current todo list."""

    @property
    def name(self) -> str:
        return "todo_read"

    @property
    def description(self) -> str:
        return "Read the current task list for this session."

    @property
    def input_schema(self) -> dict[str, Any]:
        return {"type": "object", "properties": {}}

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.SAFE

    def execute(self, **_) -> str:
        items = TODO_STORE.all()
        if not items:
            return "No tasks in the current todo list."

        lines = []
        for t in items:
            icon = {"completed": "✓", "in_progress": "→", "pending": "○"}.get(t.status, "○")
            lines.append(f"[{t.id}] {icon} [{t.priority}] {t.content} ({t.status})")
        return "\n".join(lines)
