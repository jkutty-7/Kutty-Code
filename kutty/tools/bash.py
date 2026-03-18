"""Bash/shell execution tool for Kutty Code."""

import platform
import subprocess
from pathlib import Path
from .registry import BaseTool, PermissionLevel

MAX_OUTPUT_CHARS = 50_000
TRUNCATE_HEAD = 25_000
TRUNCATE_TAIL = 25_000


class BashTool(BaseTool):

    def __init__(self, working_dir: Path | None = None):
        self.working_dir = str(working_dir) if working_dir else None

    @property
    def name(self) -> str:
        return "bash"

    @property
    def description(self) -> str:
        return (
            "Execute a shell command and return stdout/stderr output. "
            "Use for: running scripts, installing packages, git operations, "
            "compiling code, running tests, listing directories, etc. "
            "Commands run in the project's working directory."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "The shell command to execute",
                },
                "timeout": {
                    "type": "integer",
                    "description": "Timeout in seconds. Default: 120",
                },
            },
            "required": ["command"],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.DANGEROUS

    def execute(self, command: str, timeout: int = 120) -> str:
        is_windows = platform.system() == "Windows"

        try:
            if is_windows:
                result = subprocess.run(
                    command,
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    cwd=self.working_dir,
                    encoding="utf-8",
                    errors="replace",
                )
            else:
                result = subprocess.run(
                    command,
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    cwd=self.working_dir,
                    executable="/bin/bash",
                )
        except subprocess.TimeoutExpired:
            return f"Error: Command timed out after {timeout} seconds"
        except Exception as e:
            return f"Error executing command: {type(e).__name__}: {e}"

        output = result.stdout or ""
        if result.stderr:
            output += f"\nSTDERR:\n{result.stderr}"
        if result.returncode != 0:
            output += f"\n[Exit code: {result.returncode}]"

        # Truncate very large output
        if len(output) > MAX_OUTPUT_CHARS:
            output = (
                output[:TRUNCATE_HEAD]
                + f"\n... [output truncated, {len(output) - MAX_OUTPUT_CHARS} chars omitted] ...\n"
                + output[-TRUNCATE_TAIL:]
            )

        return output.strip() if output.strip() else "(no output)"
