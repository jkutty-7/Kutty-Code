"""git_log tool — browseable commit history."""

import subprocess
from ...tools.registry import BaseTool, PermissionLevel


def _run_git(args: list[str], cwd: str = ".") -> str:
    result = subprocess.run(
        ["git"] + args,
        capture_output=True, text=True, cwd=cwd,
        encoding="utf-8", errors="replace",
    )
    return result.stdout.strip()


class GitLogTool(BaseTool):

    @property
    def name(self) -> str:
        return "git_log"

    @property
    def description(self) -> str:
        return (
            "Show git commit history. Returns commit hash, author, date, and message. "
            "Filter by file, author, or limit count."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "count": {
                    "type": "integer",
                    "description": "Number of commits to show. Default: 20",
                },
                "file_path": {
                    "type": "string",
                    "description": "Show only commits that touched this file",
                },
                "author": {
                    "type": "string",
                    "description": "Filter commits by author name or email",
                },
                "branch": {
                    "type": "string",
                    "description": "Show log for a specific branch. Default: current branch",
                },
                "path": {
                    "type": "string",
                    "description": "Repository path. Default: current directory",
                },
            },
            "required": [],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.SAFE

    def execute(
        self,
        count: int = 20,
        file_path: str = None,
        author: str = None,
        branch: str = None,
        path: str = ".",
    ) -> str:
        args = [
            "log",
            f"-{count}",
            "--pretty=format:%h  %ad  %an  %s",
            "--date=short",
        ]
        if author:
            args.append(f"--author={author}")
        if branch:
            args.append(branch)
        if file_path:
            args += ["--", file_path]

        output = _run_git(args, cwd=path)
        if not output:
            return "No commits found."
        return output
