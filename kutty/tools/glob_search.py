"""Glob file search tool for Kutty Code."""

import os
from pathlib import Path
from .registry import BaseTool, PermissionLevel

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".mypy_cache", "dist", "build"}
MAX_RESULTS = 200


class GlobSearchTool(BaseTool):

    @property
    def name(self) -> str:
        return "glob_search"

    @property
    def description(self) -> str:
        return (
            "Find files matching a glob pattern. "
            "Returns file paths sorted by modification time (newest first). "
            "Use to find files by name or extension (e.g. '**/*.py', 'src/**/*.ts', '*.json')."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "pattern": {
                    "type": "string",
                    "description": "Glob pattern (e.g. '**/*.py', '*.json', 'src/**/*.ts')",
                },
                "path": {
                    "type": "string",
                    "description": "Base directory to search in. Default: current directory",
                },
            },
            "required": ["pattern"],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.SAFE

    def execute(self, pattern: str, path: str = ".") -> str:
        base = Path(path)
        if not base.exists():
            return f"Error: Path not found: {path}"

        try:
            matches = []
            for p in base.glob(pattern):
                # Skip entries in common skip directories
                parts = set(p.parts)
                if parts & SKIP_DIRS:
                    continue
                if p.is_file():
                    matches.append(p)
                    if len(matches) >= MAX_RESULTS:
                        break

            if not matches:
                return f"No files found matching: {pattern}"

            # Sort by modification time, newest first
            matches.sort(key=lambda p: p.stat().st_mtime, reverse=True)

            output = "\n".join(str(p) for p in matches)
            if len(matches) >= MAX_RESULTS:
                output += f"\n... (results truncated at {MAX_RESULTS} files)"
            return output

        except Exception as e:
            return f"Error during glob search: {e}"
