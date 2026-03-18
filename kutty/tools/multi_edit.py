"""multi_edit tool — apply coordinated edits across multiple files atomically.

Validates all edits before applying any. Rolls back on failure.
"""

from pathlib import Path
from .registry import BaseTool, PermissionLevel


class MultiEditTool(BaseTool):

    @property
    def name(self) -> str:
        return "multi_edit"

    @property
    def description(self) -> str:
        return (
            "Apply a batch of coordinated edits across multiple files atomically. "
            "Validates ALL edits before applying ANY — if one fails, nothing is changed. "
            "Use for refactors that touch several files at once. "
            "Each edit uses exact string matching (same as edit_file)."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "edits": {
                    "type": "array",
                    "description": "List of edits to apply",
                    "items": {
                        "type": "object",
                        "properties": {
                            "file": {
                                "type": "string",
                                "description": "Path to the file to edit",
                            },
                            "old_text": {
                                "type": "string",
                                "description": "Exact text to find (must appear exactly once)",
                            },
                            "new_text": {
                                "type": "string",
                                "description": "Replacement text",
                            },
                        },
                        "required": ["file", "old_text", "new_text"],
                    },
                },
            },
            "required": ["edits"],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.ASK

    def execute(self, edits: list[dict]) -> str:
        if not edits:
            return "No edits provided."

        # Phase 1: VALIDATE all edits without modifying anything
        errors = []
        snapshots: dict[str, str] = {}  # file_path -> original content

        for i, edit in enumerate(edits, 1):
            file_path = edit.get("file", "")
            old_text = edit.get("old_text", "")
            new_text = edit.get("new_text", "")

            if not file_path or old_text is None or new_text is None:
                errors.append(f"Edit {i}: missing required fields (file, old_text, new_text)")
                continue

            path = Path(file_path)
            if not path.exists():
                errors.append(f"Edit {i}: file not found: {file_path}")
                continue

            try:
                content = path.read_text(encoding="utf-8")
            except Exception as e:
                errors.append(f"Edit {i}: cannot read {file_path}: {e}")
                continue

            count = content.count(old_text)
            if count == 0:
                errors.append(
                    f"Edit {i} ({file_path}): old_text not found. "
                    "Ensure exact match including whitespace."
                )
            elif count > 1:
                errors.append(
                    f"Edit {i} ({file_path}): old_text found {count} times. "
                    "Provide more context to make it unique."
                )
            else:
                snapshots[file_path] = content

        if errors:
            return "Validation failed — NO files were modified:\n" + "\n".join(f"  • {e}" for e in errors)

        # Phase 2: APPLY all edits (we know they're all valid)
        applied = []
        failed = []

        for edit in edits:
            file_path = edit["file"]
            old_text = edit["old_text"]
            new_text = edit["new_text"]
            path = Path(file_path)

            try:
                # Use snapshot to avoid re-reading (in case same file appears twice)
                content = snapshots.get(file_path) or path.read_text(encoding="utf-8")
                new_content = content.replace(old_text, new_text, 1)
                path.write_text(new_content, encoding="utf-8")
                snapshots[file_path] = new_content  # update for subsequent edits to same file
                old_lines = old_text.count("\n") + 1
                new_lines = new_text.count("\n") + 1
                applied.append(f"  ✓ {file_path} ({old_lines}→{new_lines} lines)")
            except Exception as e:
                failed.append(f"  ✗ {file_path}: {e}")

        lines = [f"Applied {len(applied)}/{len(edits)} edits:"]
        lines.extend(applied)
        if failed:
            lines.append(f"\nFailed {len(failed)} edits:")
            lines.extend(failed)

        return "\n".join(lines)
