"""git_commit tool — stage and commit changes."""

import subprocess
from ...tools.registry import BaseTool, PermissionLevel


def _run_git(args: list[str], cwd: str = ".") -> tuple[str, str, int]:
    result = subprocess.run(
        ["git"] + args,
        capture_output=True, text=True, cwd=cwd,
        encoding="utf-8", errors="replace",
    )
    return result.stdout.strip(), result.stderr.strip(), result.returncode


class GitCommitTool(BaseTool):

    @property
    def name(self) -> str:
        return "git_commit"

    @property
    def description(self) -> str:
        return (
            "Stage files and create a git commit. "
            "Specify files to stage (or use '.' for all changes). "
            "Always requires a commit message."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "message": {
                    "type": "string",
                    "description": "Commit message",
                },
                "files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Files to stage. Use ['.'] to stage all changes",
                },
                "path": {
                    "type": "string",
                    "description": "Repository path. Default: current directory",
                },
            },
            "required": ["message"],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.ASK

    def execute(self, message: str, files: list = None, path: str = ".") -> str:
        # Stage files
        stage_targets = files if files else ["."]
        stdout, stderr, rc = _run_git(["add"] + stage_targets, cwd=path)
        if rc != 0:
            return f"Error staging files: {stderr}"

        # Commit
        stdout, stderr, rc = _run_git(["commit", "-m", message], cwd=path)
        if rc != 0:
            return f"Error committing: {stderr or stdout}"

        return stdout or "Committed successfully."
