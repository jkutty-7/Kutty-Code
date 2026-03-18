"""git_diff tool — show diffs for staged/unstaged/specific files."""

import subprocess
from ...tools.registry import BaseTool, PermissionLevel

MAX_DIFF_CHARS = 40_000


def _run_git(args: list[str], cwd: str = ".") -> str:
    result = subprocess.run(
        ["git"] + args,
        capture_output=True, text=True, cwd=cwd,
        encoding="utf-8", errors="replace",
    )
    out = result.stdout
    if result.returncode != 0 and result.stderr:
        out += f"\nSTDERR: {result.stderr}"
    return out


class GitDiffTool(BaseTool):

    @property
    def name(self) -> str:
        return "git_diff"

    @property
    def description(self) -> str:
        return (
            "Show git diffs. By default shows unstaged changes. "
            "Use staged=true for staged changes, or provide a file_path for a specific file. "
            "Can also diff between commits or branches."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "staged": {
                    "type": "boolean",
                    "description": "Show staged (cached) changes. Default: false",
                },
                "file_path": {
                    "type": "string",
                    "description": "Limit diff to a specific file or directory",
                },
                "ref": {
                    "type": "string",
                    "description": "Compare against a commit/branch (e.g. 'HEAD~1', 'main')",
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
        staged: bool = False,
        file_path: str = None,
        ref: str = None,
        path: str = ".",
    ) -> str:
        args = ["diff"]
        if staged:
            args.append("--cached")
        if ref:
            args.append(ref)
        if file_path:
            args += ["--", file_path]

        output = _run_git(args, cwd=path)

        if not output.strip():
            return "No differences found."

        if len(output) > MAX_DIFF_CHARS:
            output = output[:MAX_DIFF_CHARS] + f"\n... (diff truncated, {len(output) - MAX_DIFF_CHARS} chars omitted)"

        return output
