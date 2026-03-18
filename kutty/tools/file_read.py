"""File read tool for Kutty Code."""

from pathlib import Path
from .registry import BaseTool, PermissionLevel


class FileReadTool(BaseTool):

    @property
    def name(self) -> str:
        return "read_file"

    @property
    def description(self) -> str:
        return (
            "Read the contents of a file at the given path. "
            "Returns the file content with line numbers. "
            "Use offset and limit to read specific portions of large files."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Absolute or relative path to the file to read",
                },
                "offset": {
                    "type": "integer",
                    "description": "Line number to start reading from (1-based). Default: 1",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of lines to read. Default: 2000",
                },
            },
            "required": ["file_path"],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.SAFE

    def execute(self, file_path: str, offset: int = 1, limit: int = 2000) -> str:
        path = Path(file_path).resolve()

        if not path.exists():
            return f"Error: File not found: {path}"
        if not path.is_file():
            return f"Error: Not a file: {path}"

        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            return f"Error reading file: {e}"

        lines = content.splitlines()
        total_lines = len(lines)

        # Apply offset and limit
        start = max(0, offset - 1)
        end = min(total_lines, start + limit)
        selected = lines[start:end]

        # Format with line numbers
        width = len(str(end))
        numbered = []
        for i, line in enumerate(selected, start=start + 1):
            # Truncate very long lines
            if len(line) > 2000:
                line = line[:2000] + "..."
            numbered.append(f"{i:>{width}}\t{line}")

        result = "\n".join(numbered)

        if end < total_lines:
            result += f"\n\n... ({total_lines - end} more lines. Use offset={end + 1} to continue reading)"

        return result
