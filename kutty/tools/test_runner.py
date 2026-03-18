"""Test runner tool — auto-detects test framework and returns structured results."""

import subprocess
import re
from pathlib import Path
from .registry import BaseTool, PermissionLevel

MAX_OUTPUT = 30_000


def _detect_framework(path: Path) -> tuple[str, list[str]]:
    """Return (framework_name, command_args)."""
    # pytest
    if any((path / f).exists() for f in ["pytest.ini", "conftest.py"]):
        return "pytest", ["python", "-m", "pytest", "--tb=short", "-q"]
    if (path / "pyproject.toml").exists():
        try:
            txt = (path / "pyproject.toml").read_text()
            if "[tool.pytest" in txt:
                return "pytest", ["python", "-m", "pytest", "--tb=short", "-q"]
        except Exception:
            pass
    if (path / "setup.cfg").exists():
        try:
            txt = (path / "setup.cfg").read_text()
            if "[tool:pytest]" in txt:
                return "pytest", ["python", "-m", "pytest", "--tb=short", "-q"]
        except Exception:
            pass

    # Python unittest
    if any(path.glob("test_*.py")) or any(path.glob("tests/test_*.py")):
        return "unittest", ["python", "-m", "pytest", "--tb=short", "-q"]

    # Jest / npm test
    if (path / "package.json").exists():
        try:
            import json
            pkg = json.loads((path / "package.json").read_text())
            scripts = pkg.get("scripts", {})
            if "test" in scripts:
                return "jest", ["npm", "test", "--", "--passWithNoTests"]
        except Exception:
            pass

    # Cargo (Rust)
    if (path / "Cargo.toml").exists():
        return "cargo", ["cargo", "test"]

    # Go
    if (path / "go.mod").exists():
        return "go", ["go", "test", "./..."]

    # Default: try pytest
    return "pytest", ["python", "-m", "pytest", "--tb=short", "-q"]


def _parse_pytest_output(output: str) -> dict:
    """Extract structured pass/fail counts from pytest output."""
    result = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0, "failures": []}
    # Summary line: "3 passed, 1 failed, 2 warnings in 0.5s"
    summary = re.search(
        r"(\d+) passed|(\d+) failed|(\d+) error|(\d+) skipped", output
    )
    for m in re.finditer(r"(\d+) (passed|failed|error|skipped)", output):
        count, kind = int(m.group(1)), m.group(2)
        if kind == "passed":
            result["passed"] = count
        elif kind == "failed":
            result["failed"] = count
        elif kind == "error":
            result["errors"] = count
        elif kind == "skipped":
            result["skipped"] = count

    # Extract FAILED lines
    for m in re.finditer(r"^FAILED (.+)$", output, re.MULTILINE):
        result["failures"].append(m.group(1).strip())

    return result


class RunTestsTool(BaseTool):

    @property
    def name(self) -> str:
        return "run_tests"

    @property
    def description(self) -> str:
        return (
            "Auto-detect the test framework (pytest, jest, cargo test, go test) and run tests. "
            "Returns structured pass/fail output. "
            "Optionally run only a specific test file or test name pattern."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Project root directory. Default: current directory",
                },
                "test_path": {
                    "type": "string",
                    "description": "Specific test file or directory to run (e.g. 'tests/test_auth.py')",
                },
                "pattern": {
                    "type": "string",
                    "description": "Run only tests matching this pattern (e.g. 'test_login')",
                },
                "timeout": {
                    "type": "integer",
                    "description": "Timeout in seconds. Default: 120",
                },
            },
            "required": [],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.ASK

    def execute(
        self,
        path: str = ".",
        test_path: str = None,
        pattern: str = None,
        timeout: int = 120,
    ) -> str:
        root = Path(path)
        framework, cmd = _detect_framework(root)

        # Add optional filters
        if test_path:
            cmd.append(test_path)
        if pattern and framework == "pytest":
            cmd += ["-k", pattern]

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                cwd=str(root),
                timeout=timeout,
                encoding="utf-8",
                errors="replace",
            )
        except subprocess.TimeoutExpired:
            return f"Error: Tests timed out after {timeout}s"
        except FileNotFoundError:
            return f"Error: Could not run {cmd[0]}. Is it installed?"

        output = result.stdout + ("\nSTDERR:\n" + result.stderr if result.stderr else "")

        if len(output) > MAX_OUTPUT:
            output = output[:MAX_OUTPUT] + f"\n...(truncated)"

        # Parse structured summary for pytest
        lines = [f"Framework: {framework}", f"Command: {' '.join(cmd)}", ""]

        if framework == "pytest":
            parsed = _parse_pytest_output(output)
            status = "PASSED" if parsed["failed"] == 0 and parsed["errors"] == 0 else "FAILED"
            lines.append(f"Result: {status}")
            lines.append(
                f"  {parsed['passed']} passed, {parsed['failed']} failed, "
                f"{parsed['errors']} errors, {parsed['skipped']} skipped"
            )
            if parsed["failures"]:
                lines.append("\nFailed tests:")
                for f in parsed["failures"]:
                    lines.append(f"  - {f}")
            lines.append("\nFull output:")

        lines.append(output)
        return "\n".join(lines)
