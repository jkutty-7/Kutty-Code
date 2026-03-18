"""git_branch tool — create, switch, list, and delete branches."""

import subprocess
from ...tools.registry import BaseTool, PermissionLevel


def _run_git(args: list[str], cwd: str = ".") -> tuple[str, str, int]:
    result = subprocess.run(
        ["git"] + args,
        capture_output=True, text=True, cwd=cwd,
        encoding="utf-8", errors="replace",
    )
    return result.stdout.strip(), result.stderr.strip(), result.returncode


class GitBranchTool(BaseTool):

    @property
    def name(self) -> str:
        return "git_branch"

    @property
    def description(self) -> str:
        return (
            "Manage git branches. Actions: "
            "'list' (show all branches), "
            "'create' (create new branch), "
            "'switch' (checkout a branch), "
            "'delete' (delete a branch), "
            "'create_and_switch' (create then checkout)."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["list", "create", "switch", "delete", "create_and_switch"],
                    "description": "Branch operation to perform",
                },
                "branch_name": {
                    "type": "string",
                    "description": "Branch name (required for create/switch/delete)",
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

    def execute(self, action: str, branch_name: str = None, path: str = ".") -> str:
        if action == "list":
            stdout, _, _ = _run_git(["branch", "-a", "--sort=-committerdate"], cwd=path)
            return stdout or "No branches found."

        if not branch_name:
            return f"Error: branch_name is required for action '{action}'"

        if action == "create":
            stdout, stderr, rc = _run_git(["branch", branch_name], cwd=path)
        elif action == "switch":
            stdout, stderr, rc = _run_git(["checkout", branch_name], cwd=path)
        elif action == "delete":
            stdout, stderr, rc = _run_git(["branch", "-d", branch_name], cwd=path)
        elif action == "create_and_switch":
            stdout, stderr, rc = _run_git(["checkout", "-b", branch_name], cwd=path)
        else:
            return f"Unknown action: {action}"

        if rc != 0:
            return f"Error: {stderr or stdout}"
        return stdout or stderr or f"Done: {action} {branch_name}"
