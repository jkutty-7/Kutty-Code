"""File edit (search-and-replace) tool for Kutty Code."""

from pathlib import Path
from .registry import BaseTool, PermissionLevel


class FileEditTool(BaseTool):

    @property
    def name(self) -> str:
        return "edit_file"

    @property
    def description(self) -> str:
        return (
            "Edit a file by replacing an exact string with new content. "
            "The old_text must match exactly once in the file (including whitespace and indentation). "
            "Read the file first with read_file to get the exact text to replace. "
            "Prefer this over write_file when making targeted changes."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Path to the file to edit",
                },
                "old_text": {
                    "type": "string",
                    "description": "The exact text to find and replace (must appear exactly once)",
                },
                "new_text": {
                    "type": "string",
                    "description": "The replacement text",
                },
            },
            "required": ["file_path", "old_text", "new_text"],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.ASK

    def execute(self, file_path: str, old_text: str, new_text: str) -> str:
        path = Path(file_path)

        if not path.exists():
            return f"Error: File not found: {path}"
        if not path.is_file():
            return f"Error: Not a file: {path}"

        try:
            content = path.read_text(encoding="utf-8")
        except Exception as e:
            return f"Error reading file: {e}"

        count = content.count(old_text)
        if count == 0:
            return (
                f"Error: The specified old_text was not found in {path}.\n"
                "Make sure to use the exact text including whitespace and indentation."
            )
        if count > 1:
            return (
                f"Error: The specified old_text appears {count} times in {path}. "
                "Provide more surrounding context to make it unique."
            )

        new_content = content.replace(old_text, new_text, 1)
        path.write_text(new_content, encoding="utf-8")

        old_lines = old_text.count("\n") + 1
        new_lines = new_text.count("\n") + 1
        return (
            f"Edited {path}: replaced {old_lines} line(s) with {new_lines} line(s)"
        )
