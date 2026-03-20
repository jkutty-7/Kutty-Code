"""Hook execution engine for Kutty Code v2.

Hooks run shell commands automatically on events:
  after_file_write  — after write_file / edit_file / multi_edit
  after_edit        — alias for after_file_write
  before_commit     — before git_commit
  after_tool        — after any tool (use sparingly)

Hook YAML format:
  hooks:
    after_file_write:
      - command: "black {file}"
        match: "*.py"
      - command: "prettier --write {file}"
        match: "*.{js,ts,jsx,tsx}"
    before_commit:
      - command: "npm run lint"
"""

import fnmatch
import subprocess
from pathlib import Path
from typing import Any


class HooksEngine:
    def __init__(
        self,
        hooks: dict[str, list[dict]],
        working_dir: Path,
        ui=None,
    ):
        self.hooks = hooks        # event -> [{"command": "...", "match": "*.py"}]
        self.working_dir = Path(working_dir)
        self.ui = ui

    def run_event(self, event: str, context: dict[str, Any] | None = None) -> list[str]:
        """Run all hooks for an event. Returns list of output messages."""
        outputs = []

        # Collect hooks for this event + "after_file_write" / "after_edit" alias
        event_hooks = list(self.hooks.get(event, []))
        if event == "after_file_write":
            event_hooks += self.hooks.get("after_edit", [])
        elif event == "after_edit":
            event_hooks += self.hooks.get("after_file_write", [])

        file_path = str((context or {}).get("file", ""))

        for hook in event_hooks:
            command = hook.get("command", "").strip()
            if not command:
                continue

            match_pattern = hook.get("match", "*")

            # Check match pattern against filename and full path
            if file_path:
                fname = Path(file_path).name
                if not (fnmatch.fnmatch(fname, match_pattern) or
                        fnmatch.fnmatch(file_path, match_pattern)):
                    continue

            # Substitute {file} placeholder
            cmd = command.replace("{file}", file_path) if file_path else command

            output = self._run(cmd)
            msg = f"[hook:{event}] {command[:50]}"
            if output:
                msg += f"\n  {output[:300]}"
            outputs.append(msg)

            if self.ui:
                self.ui.show_info(msg)

        return outputs

    def _run(self, command: str) -> str:
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                cwd=str(self.working_dir),
                timeout=60,
            )
            out = (result.stdout + result.stderr).strip()
            return out[:500] if out else ""
        except subprocess.TimeoutExpired:
            return "Hook timed out after 60s"
        except Exception as e:
            return f"Hook error: {e}"


def make_hooks_engine(working_dir: Path, ui=None) -> HooksEngine:
    """Convenience: load hooks from disk and return a HooksEngine."""
    from .loader import load_hooks
    hooks = load_hooks(working_dir)
    return HooksEngine(hooks, working_dir, ui)
