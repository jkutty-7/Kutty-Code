"""File write tool for Kutty Code."""

from pathlib import Path
from .registry import BaseTool, PermissionLevel


class FileWriteTool(BaseTool):

    @property
    def name(self) -> str:
        return "write_file"

    @property
    def description(self) -> str:
        return (
            "Write content to a file. Creates the file and any necessary parent directories. "
            "Overwrites the file if it already exists. "
            "Use this to create new files or completely replace file contents."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Path to the file to write (relative or absolute)",
                },
                "content": {
                    "type": "string",
                    "description": "The content to write to the file",
                },
            },
            "required": ["file_path", "content"],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.ASK

    def execute(self, file_path: str, content: str) -> str:
        path = Path(file_path)

        # Create parent directories if needed
        path.parent.mkdir(parents=True, exist_ok=True)

        existed = path.exists()
        path.write_text(content, encoding="utf-8")

        action = "Updated" if existed else "Created"
        lines = content.count("\n") + 1
        return f"{action} {path} ({lines} lines, {len(content.encode())} bytes)"
