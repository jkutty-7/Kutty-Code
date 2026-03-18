"""Subagent system — async parallel agents, 7 types, worktree isolation."""

import subprocess
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import anthropic

from ..config import KuttyConfig
from ..tools.registry import ToolRegistry, BaseTool, PermissionLevel
from ..ui.terminal import TerminalUI
from .prompts import SUBAGENT_PROMPTS

# Tools available per subagent type (None = all tools)
SUBAGENT_TOOLS: dict[str, set[str] | None] = {
    "explore":   {"read_file", "grep_search", "glob_search", "search_codebase", "get_symbol_info"},
    "plan":      {"read_file", "grep_search", "glob_search", "search_codebase", "get_symbol_info"},
    "implement": None,
    "test":      {"read_file", "grep_search", "glob_search", "run_tests", "bash", "edit_file", "write_file"},
    "review":    {"read_file", "grep_search", "glob_search", "git_diff", "git_status"},
    "debug":     {"read_file", "grep_search", "glob_search", "bash", "run_tests", "edit_file", "search_codebase"},
    "refactor":  None,
    "general":   None,
}

VALID_TYPES = list(SUBAGENT_TOOLS.keys())

# Serialize permission prompts across threads
_permission_lock = threading.Lock()


class SubagentManager:
    def __init__(
        self,
        client: anthropic.Anthropic,
        config: KuttyConfig,
        tool_registry: ToolRegistry,
        ui: TerminalUI,
        permission_checker=None,
    ):
        self.client = client
        self.config = config
        self.full_registry = tool_registry
        self.ui = ui
        self.permission_checker = permission_checker

    # ------------------------------------------------------------------
    # Single agent spawn (sequential)
    # ------------------------------------------------------------------

    def spawn(
        self,
        agent_type: str,
        task: str,
        context: str = "",
        working_dir: Path | None = None,
        use_worktree: bool = False,
    ) -> str:
        """Spawn a subagent, run to completion, return final text."""
        from .loop import AgentLoop

        if agent_type not in VALID_TYPES:
            return f"Error: unknown agent type '{agent_type}'. Valid: {', '.join(VALID_TYPES)}"

        effective_dir = working_dir or Path(self.config.working_directory)
        worktree_path = None

        # -- Worktree isolation (3.3) --
        if use_worktree:
            worktree_path, err = _create_worktree(effective_dir)
            if err:
                return f"Error creating worktree: {err}"
            effective_dir = worktree_path
            self.ui.show_info(f"Subagent running in isolated worktree: {worktree_path}")

        self.ui.show_subagent_start(agent_type, task)

        sub_registry = self._build_registry(agent_type, effective_dir)

        def safe_permission(tool_name, tool_input, level):
            with _permission_lock:
                return self.permission_checker(tool_name, tool_input, level) if self.permission_checker else True

        sub_loop = AgentLoop(
            client=self.client,
            config=self.config,
            tool_registry=sub_registry,
            ui=self.ui,
            permission_checker=safe_permission,
        )
        sub_loop.set_system_prompt(SUBAGENT_PROMPTS.get(agent_type, SUBAGENT_PROMPTS["general"]))

        message = f"{context}\n\nTask: {task}" if context else task
        try:
            sub_loop.run_turn(message)
        finally:
            self.ui.show_subagent_end(agent_type)
            if use_worktree and worktree_path:
                _cleanup_worktree(Path(self.config.working_directory), worktree_path)

        return _extract_final_text(sub_loop.conversation)

    # ------------------------------------------------------------------
    # Parallel agent spawning (3.1)
    # ------------------------------------------------------------------

    def spawn_parallel(self, tasks: list[dict], max_workers: int = 5) -> list[dict]:
        """Spawn multiple subagents in parallel. Returns results in completion order."""
        results = []
        with ThreadPoolExecutor(max_workers=min(max_workers, len(tasks))) as pool:
            futures = {
                pool.submit(
                    self.spawn,
                    t.get("agent_type", "general"),
                    t["task"],
                    t.get("context", ""),
                ): t
                for t in tasks
            }
            for future in as_completed(futures):
                task_def = futures[future]
                try:
                    result = future.result()
                except Exception as e:
                    result = f"Error: {e}"
                results.append({
                    "agent_type": task_def.get("agent_type", "general"),
                    "task": task_def["task"],
                    "result": result,
                })
        return results

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _build_registry(self, agent_type: str, working_dir: Path = None) -> ToolRegistry:
        allowed = SUBAGENT_TOOLS.get(agent_type)
        registry = ToolRegistry()
        for name, tool in self.full_registry.all_tools().items():
            # Never allow recursive spawning
            if name in ("spawn_subagent", "spawn_parallel_subagents"):
                continue
            if allowed is None or name in allowed:
                registry.register(tool)

        # If worktree dir differs, re-register bash with new cwd
        if working_dir and str(working_dir) != str(self.config.working_directory):
            from ..tools.bash import BashTool
            registry.register(BashTool(working_dir))

        return registry


# ------------------------------------------------------------------
# Git worktree helpers (3.3)
# ------------------------------------------------------------------

def _create_worktree(repo_dir: Path) -> tuple[Path | None, str | None]:
    """Create a git worktree under .kutty/worktrees/."""
    import uuid
    wt_base = repo_dir / ".kutty" / "worktrees"
    wt_base.mkdir(parents=True, exist_ok=True)
    wt_path = wt_base / f"agent-{uuid.uuid4().hex[:8]}"

    result = subprocess.run(
        ["git", "worktree", "add", str(wt_path), "HEAD"],
        capture_output=True, text=True, cwd=str(repo_dir),
    )
    if result.returncode != 0:
        return None, result.stderr.strip() or "git worktree add failed"
    return wt_path, None


def _cleanup_worktree(repo_dir: Path, wt_path: Path) -> None:
    subprocess.run(
        ["git", "worktree", "remove", "--force", str(wt_path)],
        capture_output=True, cwd=str(repo_dir),
    )
    if wt_path.exists():
        shutil.rmtree(wt_path, ignore_errors=True)


def _extract_final_text(conversation: list[dict]) -> str:
    for msg in reversed(conversation):
        if msg.get("role") == "assistant":
            content = msg.get("content", [])
            if isinstance(content, list):
                texts = [b["text"] for b in content if b.get("type") == "text"]
                if texts:
                    return "\n".join(texts)
            elif isinstance(content, str):
                return content
    return "(subagent produced no text output)"


# ------------------------------------------------------------------
# Tools exposed to main agent
# ------------------------------------------------------------------

class SpawnSubagentTool(BaseTool):

    def __init__(self, manager: SubagentManager):
        self._manager = manager

    @property
    def name(self) -> str:
        return "spawn_subagent"

    @property
    def description(self) -> str:
        return (
            "Spawn a specialized sub-agent for a complex task.\n"
            "Types: explore, plan, implement, test, review, debug, refactor, general\n"
            "  explore   — read-only codebase investigation\n"
            "  plan      — analyze code and produce implementation plan\n"
            "  implement — execute a coding task with full write access\n"
            "  test      — run tests and fix failures\n"
            "  review    — code review with structured feedback\n"
            "  debug     — diagnose and fix a specific bug\n"
            "  refactor  — safe multi-file restructuring with test verification\n"
            "  general   — all tools, general purpose\n"
            "Set use_worktree=true for isolated git worktree (safe for risky changes)."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "agent_type": {"type": "string", "enum": VALID_TYPES},
                "task": {"type": "string", "description": "Detailed task description"},
                "context": {"type": "string", "description": "Additional context"},
                "use_worktree": {"type": "boolean", "description": "Run in isolated git worktree"},
            },
            "required": ["agent_type", "task"],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.SAFE

    def execute(self, agent_type: str, task: str, context: str = "", use_worktree: bool = False) -> str:
        return self._manager.spawn(agent_type, task, context, use_worktree=use_worktree)


class SpawnParallelSubagentsTool(BaseTool):

    def __init__(self, manager: SubagentManager):
        self._manager = manager

    @property
    def name(self) -> str:
        return "spawn_parallel_subagents"

    @property
    def description(self) -> str:
        return (
            "Spawn multiple sub-agents in PARALLEL for independent tasks. "
            "All run concurrently (up to 5). Returns all results when all finish. "
            "Use when tasks are independent — e.g. explore 3 different modules simultaneously."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "tasks": {
                    "type": "array",
                    "description": "List of tasks to run in parallel",
                    "items": {
                        "type": "object",
                        "properties": {
                            "agent_type": {"type": "string", "enum": VALID_TYPES},
                            "task": {"type": "string"},
                            "context": {"type": "string"},
                        },
                        "required": ["agent_type", "task"],
                    },
                },
            },
            "required": ["tasks"],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.SAFE

    def execute(self, tasks: list[dict]) -> str:
        if not tasks:
            return "No tasks provided."
        if len(tasks) > 5:
            return "Error: maximum 5 parallel subagents at once."

        self._manager.ui.show_info(f"Spawning {len(tasks)} parallel subagents...")
        results = self._manager.spawn_parallel(tasks)

        parts = []
        for r in results:
            parts.append(f"=== [{r['agent_type'].upper()}] {r['task'][:80]} ===\n{r['result']}")
        return "\n\n".join(parts)
