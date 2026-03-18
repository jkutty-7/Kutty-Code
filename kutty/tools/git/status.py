"""git_status tool — structured view of repo state."""

import subprocess
from ...tools.registry import BaseTool, PermissionLevel


def _run_git(args: list[str], cwd: str = None) -> tuple[str, str, int]:
    result = subprocess.run(
        ["git"] + args,
        capture_output=True, text=True, cwd=cwd,
        encoding="utf-8", errors="replace",
    )
    return result.stdout.strip(), result.stderr.strip(), result.returncode


class GitStatusTool(BaseTool):

    @property
    def name(self) -> str:
        return "git_status"

    @property
    def description(self) -> str:
        return (
            "Show the current git repository status: current branch, staged changes, "
            "unstaged changes, and untracked files. Structured and easy to read."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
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

    def execute(self, path: str = ".") -> str:
        branch, _, rc = _run_git(["branch", "--show-current"], cwd=path)
        if rc != 0:
            return "Error: Not a git repository (or git not installed)"

        porcelain, _, _ = _run_git(["status", "--porcelain"], cwd=path)
        ahead_behind, _, _ = _run_git(
            ["rev-list", "--left-right", "--count", "HEAD...@{upstream}"],
            cwd=path,
        )

        lines = ["=== Git Status ===", f"Branch: {branch or '(detached HEAD)'}"]

        if ahead_behind and "@" not in ahead_behind:
            parts = ahead_behind.split()
            if len(parts) == 2:
                ahead, behind = parts
                if ahead != "0":
                    lines.append(f"Ahead of remote by {ahead} commit(s)")
                if behind != "0":
                    lines.append(f"Behind remote by {behind} commit(s)")

        staged, unstaged, untracked = [], [], []
        for line in (porcelain or "").splitlines():
            if not line:
                continue
            xy, fname = line[:2], line[3:]
            x, y = xy[0], xy[1]
            if x != " " and x != "?":
                staged.append(f"  {x}  {fname}")
            if y == "M" or y == "D":
                unstaged.append(f"  {y}  {fname}")
            if x == "?" and y == "?":
                untracked.append(f"  {fname}")

        if staged:
            lines.append("\nStaged changes (to be committed):")
            lines.extend(staged)
        if unstaged:
            lines.append("\nUnstaged changes:")
            lines.extend(unstaged)
        if untracked:
            lines.append(f"\nUntracked files ({len(untracked)} files):")
            lines.extend(untracked[:10])
            if len(untracked) > 10:
                lines.append(f"  ... and {len(untracked) - 10} more")
        if not staged and not unstaged and not untracked:
            lines.append("\nWorking tree clean.")

        return "\n".join(lines)
