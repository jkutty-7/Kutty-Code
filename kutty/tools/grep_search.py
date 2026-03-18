"""Grep/content search tool for Kutty Code."""

import os
import re
from pathlib import Path
from fnmatch import fnmatch
from .registry import BaseTool, PermissionLevel

MAX_RESULTS = 100
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".mypy_cache", "dist", "build"}


class GrepSearchTool(BaseTool):

    @property
    def name(self) -> str:
        return "grep_search"

    @property
    def description(self) -> str:
        return (
            "Search for a regex pattern in file contents. "
            "Returns matching lines with file paths and line numbers. "
            "Use to find function definitions, variable usage, imports, etc."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "pattern": {
                    "type": "string",
                    "description": "Regex pattern to search for (e.g. 'def main', 'import os', 'class\\s+\\w+')",
                },
                "path": {
                    "type": "string",
                    "description": "Directory or file to search in. Default: current directory",
                },
                "include": {
                    "type": "string",
                    "description": "Glob pattern to filter files (e.g. '*.py', '*.ts'). Default: all files",
                },
                "case_insensitive": {
                    "type": "boolean",
                    "description": "Case insensitive search. Default: false",
                },
            },
            "required": ["pattern"],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.SAFE

    def execute(
        self,
        pattern: str,
        path: str = ".",
        include: str = None,
        case_insensitive: bool = False,
    ) -> str:
        try:
            flags = re.IGNORECASE if case_insensitive else 0
            compiled = re.compile(pattern, flags)
        except re.error as e:
            return f"Error: Invalid regex pattern: {e}"

        search_path = Path(path)
        if not search_path.exists():
            return f"Error: Path not found: {path}"

        results = []

        if search_path.is_file():
            files_to_search = [search_path]
        else:
            files_to_search = self._walk(search_path, include)

        for file_path in files_to_search:
            if len(results) >= MAX_RESULTS:
                break
            try:
                text = file_path.read_text(encoding="utf-8", errors="replace")
                for lineno, line in enumerate(text.splitlines(), 1):
                    if compiled.search(line):
                        # Truncate very long matching lines
                        display = line.rstrip()
                        if len(display) > 200:
                            display = display[:200] + "..."
                        results.append(f"{file_path}:{lineno}: {display}")
                        if len(results) >= MAX_RESULTS:
                            break
            except Exception:
                continue

        if not results:
            return f"No matches found for pattern: {pattern}"

        output = "\n".join(results)
        if len(results) >= MAX_RESULTS:
            output += f"\n... (results truncated at {MAX_RESULTS} matches)"
        return output

    def _walk(self, base: Path, include: str | None) -> list[Path]:
        files = []
        for dirpath, dirnames, filenames in os.walk(base):
            # Skip common non-source directories
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
            for filename in filenames:
                if include and not fnmatch(filename, include):
                    continue
                # Skip binary-likely files by extension
                ext = Path(filename).suffix.lower()
                if ext in {".pyc", ".pyo", ".exe", ".dll", ".so", ".bin", ".jpg", ".png", ".gif", ".pdf"}:
                    continue
                files.append(Path(dirpath) / filename)
        return files
