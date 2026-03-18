"""git_stash tool — stash and restore working changes."""

import subprocess
from ...tools.registry import BaseTool, PermissionLevel


def _run_git(args: list[str], cwd: str = ".") -> tuple[str, str, int]:
    result = subprocess.run(
        ["git"] + args,
        capture_output=True, text=True, cwd=cwd,
        encoding="utf-8", errors="replace",
    )
    return result.stdout.strip(), result.stderr.strip(), result.returncode


class GitStashTool(BaseTool):

    @property
    def name(self) -> str:
        return "git_stash"

    @property
    def description(self) -> str:
        return (
            "Manage git stash. Actions: "
            "'save' (stash current changes), "
            "'pop' (restore most recent stash), "
            "'list' (show all stashes), "
            "'drop' (delete a stash entry)."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["save", "pop", "list", "drop"],
                    "description": "Stash operation",
                },
                "message": {
                    "type": "string",
                    "description": "Optional description for 'save' action",
                },
                "stash_ref": {
                    "type": "string",
                    "description": "Stash reference for 'drop' (e.g. 'stash@{0}'). Default: stash@{0}",
                },
                "path": {
                    "type": "string",
                    "description": "Repository path. Default: current directory",
                },
            },
            "required": ["action"],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.ASK

    def execute(
        self, action: str, message: str = None, stash_ref: str = "stash@{0}", path: str = "."
    ) -> str:
        if action == "list":
            stdout, _, _ = _run_git(["stash", "list"], cwd=path)
            return stdout or "No stashes found."
        elif action == "save":
            args = ["stash", "push"]
            if message:
                args += ["-m", message]
            stdout, stderr, rc = _run_git(args, cwd=path)
        elif action == "pop":
            stdout, stderr, rc = _run_git(["stash", "pop"], cwd=path)
        elif action == "drop":
            stdout, stderr, rc = _run_git(["stash", "drop", stash_ref], cwd=path)
        else:
            return f"Unknown action: {action}"

        if rc != 0:
            return f"Error: {stderr or stdout}"
        return stdout or f"Done: stash {action}"
