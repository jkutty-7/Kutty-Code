"""Core agent loop for Kutty Code v2.

New features over v1:
  - Plan mode: when active, write-tools are blocked until user approves a plan
  - Tool-call counting for stats
  - File-modification tracking for hooks and stats
"""

import anthropic
from ..config import KuttyConfig
from ..tools.registry import ToolRegistry, PermissionLevel
from ..ui.terminal import TerminalUI
from .context_manager import ContextManager

# Tools that modify files — used by plan mode and hooks
WRITE_TOOLS = frozenset({
    "write_file", "edit_file", "multi_edit",
    "git_commit", "git_branch", "git_stash",
    "run_tests", "bash", "notebook_edit",
})

# Tools that write files (for hooks)
FILE_WRITE_TOOLS = frozenset({"write_file", "edit_file", "multi_edit"})


class AgentLoop:
    """The core agentic loop: message → LLM → tool_use → execute → loop."""

    def __init__(
        self,
        client: anthropic.Anthropic,
        config: KuttyConfig,
        tool_registry: ToolRegistry,
        ui: TerminalUI,
        permission_checker=None,
        context_manager: ContextManager | None = None,
        hooks_engine=None,
    ):
        self.client = client
        self.config = config
        self.tools = tool_registry
        self.ui = ui
        self.permission_checker = permission_checker
        self.context_manager = context_manager
        self.hooks_engine = hooks_engine

        self.conversation: list[dict] = []
        self.system_prompt: str = ""

        # Plan mode state
        self.plan_mode: bool = False
        self._plan_approved: bool = False

        # Stats tracking
        self.tool_call_count: int = 0
        self.files_modified: set[str] = set()

    def set_system_prompt(self, prompt: str) -> None:
        self.system_prompt = prompt

    def set_plan_mode(self, enabled: bool) -> None:
        """Enable or disable plan mode."""
        self.plan_mode = enabled
        self._plan_approved = False
        status = "enabled" if enabled else "disabled"
        self.ui.show_info(f"Plan mode {status}.")

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def run_turn(self, user_message: str) -> None:
        """Process one user turn. May involve multiple LLM ↔ tool iterations."""
        checkpoint = len(self.conversation)
        self.conversation.append({"role": "user", "content": user_message})

        # Reset plan approval at start of each turn
        self._plan_approved = False

        try:
            self._run_loop()
        except (KeyboardInterrupt, Exception):
            self.conversation = self.conversation[:checkpoint]
            raise

    # ------------------------------------------------------------------
    # Inner loop
    # ------------------------------------------------------------------

    def _run_loop(self) -> None:
        # Auto-compact if the context is getting large
        if self.context_manager:
            self.conversation, was_compacted = self.context_manager.compact_if_needed(
                self.conversation
            )
            if was_compacted:
                self.ui.show_info("Context auto-compacted to stay within limits.")

        for iteration in range(self.config.max_iterations):
            collected_content = self._stream_response()

            tool_uses = [b for b in collected_content if b["type"] == "tool_use"]

            if not tool_uses:
                # Pure text response — turn complete
                self.conversation.append({"role": "assistant", "content": collected_content})
                break

            # Append assistant turn (text + tool calls)
            self.conversation.append({"role": "assistant", "content": collected_content})

            # Execute each tool
            tool_results = []
            for tool_call in tool_uses:
                tool_name  = tool_call["name"]
                tool_input = tool_call["input"]
                tool_id    = tool_call["id"]

                result_text = self._execute_tool(tool_name, tool_input)

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_id,
                    "content": result_text,
                })

            # Return tool results to LLM
            self.conversation.append({"role": "user", "content": tool_results})
        else:
            self.ui.show_warning(
                f"Reached maximum iterations ({self.config.max_iterations}) for this turn."
            )

    # ------------------------------------------------------------------
    # Tool execution
    # ------------------------------------------------------------------

    def _execute_tool(self, tool_name: str, tool_input: dict) -> str:
        """Run a single tool and return its text result."""
        # Plan mode: block write tools until the plan is approved
        if self.plan_mode and not self._plan_approved and tool_name in WRITE_TOOLS:
            return self._handle_plan_gate(tool_name, tool_input)

        tool = self.tools.get(tool_name)
        if tool is None:
            return f"Error: Unknown tool '{tool_name}'"

        # Permission check
        if self.permission_checker and not self.permission_checker(
            tool_name, tool_input, tool.permission_level
        ):
            return "Permission denied by user."

        self.ui.show_tool_execution(tool_name, tool_input)
        self.tool_call_count += 1

        try:
            result_text = tool.execute(**tool_input)
        except Exception as e:
            result_text = f"Error executing {tool_name}: {type(e).__name__}: {e}"

        self.ui.show_tool_result(tool_name, result_text)

        # Track file modifications
        if tool_name in FILE_WRITE_TOOLS:
            file_path = (
                tool_input.get("file_path")
                or tool_input.get("path")
                or ""
            )
            if file_path:
                self.files_modified.add(str(file_path))

            # Fire after_file_write hooks
            if self.hooks_engine:
                self.hooks_engine.run_event(
                    "after_file_write",
                    context={"file": file_path},
                )

            # For multi_edit, fire hooks for each edited file
            if tool_name == "multi_edit":
                for edit in tool_input.get("edits", []):
                    ef = edit.get("file", "")
                    if ef:
                        self.files_modified.add(str(ef))
                        if self.hooks_engine:
                            self.hooks_engine.run_event(
                                "after_file_write",
                                context={"file": ef},
                            )

        # Before-commit hook
        if tool_name == "git_commit" and self.hooks_engine:
            self.hooks_engine.run_event("before_commit", context={})

        return result_text

    # ------------------------------------------------------------------
    # Plan mode gate
    # ------------------------------------------------------------------

    def _handle_plan_gate(self, tool_name: str, tool_input: dict) -> str:
        """Block a write tool in plan mode and ask for user approval."""
        self.ui.console.print()
        self.ui.console.print(
            "[bold yellow]Plan Mode:[/bold yellow] The agent wants to execute "
            f"[bold]{tool_name}[/bold] but plan mode requires your approval first.\n"
            "Reply with:\n"
            "  [bold]proceed[/bold]  — approve this and all remaining writes in this turn\n"
            "  [bold]skip[/bold]     — skip this specific write\n"
            "  [bold]abort[/bold]    — cancel the entire turn\n"
        )
        self.ui.console.print(f"  Tool: {tool_name}")
        for k, v in tool_input.items():
            preview = str(v)[:200]
            self.ui.console.print(f"  {k}: {preview}")
        self.ui.console.print()

        while True:
            choice = input("  approve? [proceed/skip/abort] > ").strip().lower()
            if choice in ("proceed", "p"):
                self._plan_approved = True
                # Re-execute with approval
                return self._execute_tool(tool_name, tool_input)
            elif choice in ("skip", "s"):
                return f"[Plan mode] Skipped {tool_name} — user chose not to proceed."
            elif choice in ("abort", "a"):
                raise KeyboardInterrupt("Plan mode: user aborted.")
            else:
                self.ui.console.print("  [dim]Please enter: proceed, skip, or abort[/dim]")

    # ------------------------------------------------------------------
    # LLM streaming
    # ------------------------------------------------------------------

    def _stream_response(self) -> list[dict]:
        """Stream the LLM response and collect content blocks."""
        collected_blocks: list[dict] = []
        tool_schemas = self.tools.all_schemas()

        # Build system prompt — inject plan mode notice if active
        system = self.system_prompt
        if self.plan_mode:
            system += (
                "\n\n## Plan Mode Active\n"
                "Plan mode is currently ENABLED. Before executing any write operations "
                "(write_file, edit_file, multi_edit, bash, git_commit, etc.), you MUST "
                "first present a detailed plan describing exactly what changes you intend "
                "to make and why. Then wait for the user to explicitly approve with "
                "'proceed' before using any write tools. Do NOT call write tools without "
                "first explaining your plan in plain text."
            )

        kwargs = {
            "model":       self.config.model,
            "max_tokens":  self.config.max_tokens,
            "messages":    self.conversation,
            "temperature": self.config.temperature,
        }
        if system:
            kwargs["system"] = system
        if tool_schemas:
            kwargs["tools"] = tool_schemas

        try:
            with self.client.messages.stream(**kwargs) as stream:
                for event in stream:
                    if not hasattr(event, "type"):
                        continue

                    if event.type == "text":
                        self.ui.stream_text(event.text)

                    elif event.type == "content_block_stop":
                        block = event.content_block
                        if block.type == "text":
                            collected_blocks.append({
                                "type": "text",
                                "text": block.text,
                            })
                        elif block.type == "tool_use":
                            collected_blocks.append({
                                "type": "tool_use",
                                "id":    block.id,
                                "name":  block.name,
                                "input": block.input if isinstance(block.input, dict) else {},
                            })

                    elif event.type == "message_stop" and self.context_manager:
                        try:
                            msg = stream.get_final_message()
                            if msg and msg.usage:
                                self.context_manager.record_usage(
                                    msg.usage.input_tokens,
                                    msg.usage.output_tokens,
                                )
                        except Exception:
                            pass
        finally:
            self.ui.end_stream()

        return collected_blocks
