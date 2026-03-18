"""KuttyApp v2 — wires all components together and runs the REPL."""

import platform
import sys
import anthropic

from .config import KuttyConfig

# Tools
from .tools.registry import ToolRegistry
from .tools.file_read import FileReadTool
from .tools.file_write import FileWriteTool
from .tools.file_edit import FileEditTool
from .tools.bash import BashTool
from .tools.grep_search import GrepSearchTool
from .tools.glob_search import GlobSearchTool
from .tools.multi_edit import MultiEditTool
from .tools.test_runner import RunTestsTool
from .tools.symbol_search import SearchCodebaseTool, GetSymbolInfoTool
from .tools.git.status import GitStatusTool
from .tools.git.diff import GitDiffTool
from .tools.git.log import GitLogTool
from .tools.git.commit import GitCommitTool
from .tools.git.branch import GitBranchTool
from .tools.git.stash import GitStashTool
from .tools.web.fetch import FetchUrlTool
from .tools.web.search import WebSearchTool

# Agent
from .agent.loop import AgentLoop
from .agent.subagent import SubagentManager, SpawnSubagentTool, SpawnParallelSubagentsTool
from .agent.prompts import MAIN_SYSTEM_PROMPT
from .agent.context_manager import ContextManager
from .agent.pipeline import PipelineRunner

# Permissions, UI, Session, Context
from .permissions.manager import PermissionManager
from .ui.terminal import TerminalUI
from .ui.input import InputHandler
from .session.manager import SessionManager
from .context.project import load_project_context

HELP_TEXT = """
[bold cyan]Kutty Code v2[/bold cyan] — Commands:

  [bold]/help[/bold]                   Show this help
  [bold]/clear[/bold]                  Clear conversation history
  [bold]/save[/bold]                   Save current session
  [bold]/load[/bold] <id>              Load a saved session
  [bold]/sessions[/bold]               List saved sessions
  [bold]/model[/bold] [name]           Show or set the model
  [bold]/compact[/bold]                Summarize old conversation to free context
  [bold]/context[/bold]                Show token usage and context bar
  [bold]/index[/bold]                  Rebuild the codebase symbol index
  [bold]/pipeline[/bold] <name> [task] Run a named agent pipeline workflow
  [bold]/pipeline list[/bold]          List available workflows
  [bold]/pipeline new[/bold]           Create .kutty/workflows/ with an example
  [bold]/exit[/bold]                   Save and exit

  [dim]Ctrl+C  Cancel current operation[/dim]
  [dim]Ctrl+D  Save and exit[/dim]
"""


class KuttyApp:
    def __init__(self):
        self.config = KuttyConfig.load()
        self.client = anthropic.Anthropic(api_key=self.config.api_key)
        self.ui = TerminalUI()
        self.input_handler = InputHandler()
        self.session_manager = SessionManager(self.config.session_dir)
        self.session_id = self.session_manager.new_session_id()

        # Context manager (token tracking + auto-compaction)
        self.context_manager = ContextManager()

        # Permission system
        self.permissions = PermissionManager(ui=self.ui)

        # Tool registry — all v2 tools
        self.tool_registry = ToolRegistry()
        self._register_tools()

        # Subagent system
        self.subagent_manager = SubagentManager(
            client=self.client,
            config=self.config,
            tool_registry=self.tool_registry,
            ui=self.ui,
            permission_checker=self._check_permission,
        )
        self.tool_registry.register(SpawnSubagentTool(self.subagent_manager))
        self.tool_registry.register(SpawnParallelSubagentsTool(self.subagent_manager))

        # Pipeline runner (3.4)
        self.pipeline_runner = PipelineRunner(
            subagent_manager=self.subagent_manager,
            ui=self.ui,
            working_dir=self.config.working_directory,
        )

        # Core agent loop
        self.agent = AgentLoop(
            client=self.client,
            config=self.config,
            tool_registry=self.tool_registry,
            ui=self.ui,
            permission_checker=self._check_permission,
            context_manager=self.context_manager,
        )

        # Wire compaction callback into context manager
        self.context_manager.set_compact_callback(self._do_compact)

        # Load project context and build system prompt
        project_ctx = load_project_context(self.config.working_directory)
        ctx_section = f"\n## Loaded Project Context\n{project_ctx}" if project_ctx else ""
        self.agent.set_system_prompt(
            MAIN_SYSTEM_PROMPT.format(
                working_directory=self.config.working_directory,
                platform=platform.system(),
                project_context=ctx_section,
            )
        )

    def _register_tools(self) -> None:
        wd = self.config.working_directory
        # File operations
        self.tool_registry.register(FileReadTool())
        self.tool_registry.register(FileWriteTool())
        self.tool_registry.register(FileEditTool())
        self.tool_registry.register(MultiEditTool())
        # Search
        self.tool_registry.register(GrepSearchTool())
        self.tool_registry.register(GlobSearchTool())
        self.tool_registry.register(SearchCodebaseTool())
        self.tool_registry.register(GetSymbolInfoTool())
        # Execution
        self.tool_registry.register(BashTool(wd))
        self.tool_registry.register(RunTestsTool())
        # Git
        self.tool_registry.register(GitStatusTool())
        self.tool_registry.register(GitDiffTool())
        self.tool_registry.register(GitLogTool())
        self.tool_registry.register(GitCommitTool())
        self.tool_registry.register(GitBranchTool())
        self.tool_registry.register(GitStashTool())
        # Web
        self.tool_registry.register(FetchUrlTool())
        self.tool_registry.register(WebSearchTool())

    def _check_permission(self, tool_name: str, tool_input: dict, level) -> bool:
        return self.permissions.check(tool_name, tool_input, level)

    def run(self) -> None:
        """Main REPL loop."""
        self.ui.show_welcome()
        self.ui.show_info(
            f"Model: {self.config.model}  |  "
            f"Tools: {len(self.tool_registry.all_tools())}  |  "
            f"Session: {self.session_id}"
        )
        self.ui.console.print()

        while True:
            user_input = self.input_handler.get_input()

            if user_input is None:
                self._save_and_exit()

            if user_input == "":
                continue

            if user_input.startswith("/"):
                should_exit = self._handle_command(user_input)
                if should_exit:
                    break
                continue

            try:
                self.agent.run_turn(user_input)
                # Show context usage after each turn
                if self.context_manager:
                    self.ui.console.print(
                        self.context_manager.context_bar(self.agent.conversation),
                        highlight=False,
                    )
            except KeyboardInterrupt:
                self.ui.console.print("\n[yellow]Interrupted.[/yellow]")
            except anthropic.APIStatusError as e:
                self.ui.show_error(f"API error {e.status_code}: {e.message}")
            except anthropic.APIConnectionError as e:
                self.ui.show_error(f"Connection error: {e}")
            except Exception as e:
                self.ui.show_error(f"Unexpected error: {type(e).__name__}: {e}")

    def _handle_command(self, command: str) -> bool:
        parts = command.strip().split(maxsplit=1)
        cmd = parts[0].lower()
        arg = parts[1] if len(parts) > 1 else ""

        if cmd == "/help":
            self.ui.console.print(HELP_TEXT)

        elif cmd == "/clear":
            self.agent.conversation.clear()
            self.permissions.reset_session()
            self.ui.show_info("Conversation cleared.")

        elif cmd == "/save":
            path = self.session_manager.save(self.session_id, self.agent.conversation)
            self.ui.show_info(f"Session saved: {path}")

        elif cmd == "/load":
            if not arg:
                self.ui.show_error("Usage: /load <session_id>")
                return False
            conv = self.session_manager.load(arg)
            if conv is not None:
                self.agent.conversation = conv
                self.ui.show_info(f"Loaded session '{arg}' ({len(conv)} messages).")
            else:
                self.ui.show_error(f"Session not found: {arg}")

        elif cmd == "/sessions":
            sessions = self.session_manager.list_sessions()
            if not sessions:
                self.ui.show_info("No saved sessions.")
            else:
                self.ui.console.print("\n[bold]Saved sessions:[/bold]")
                for s in sessions:
                    self.ui.console.print(
                        f"  [cyan]{s['id']}[/cyan]  "
                        f"[dim]{s['messages']} messages  {s['timestamp']}[/dim]"
                    )
                self.ui.console.print()

        elif cmd == "/model":
            if not arg:
                self.ui.show_info(f"Current model: {self.config.model}")
            else:
                self.config.model = arg
                self.ui.show_info(f"Model set to: {self.config.model}")

        elif cmd == "/compact":
            self._manual_compact()

        elif cmd == "/context":
            bar = self.context_manager.context_bar(self.agent.conversation)
            self.ui.console.print(bar, highlight=False)
            self.ui.console.print(f"  {self.context_manager.usage.summary()}")

        elif cmd == "/index":
            self._rebuild_index()

        elif cmd == "/pipeline":
            self._handle_pipeline(arg)

        elif cmd == "/exit":
            self._save_and_exit()

        else:
            self.ui.show_error(f"Unknown command: {cmd}. Type /help for commands.")

        return False

    def _handle_pipeline(self, arg: str) -> None:
        if not arg or arg.strip() == "list":
            workflows = self.pipeline_runner.list_workflows()
            if not workflows:
                self.ui.show_info(
                    "No workflows found. Run '/pipeline new' to create the workflows directory."
                )
            else:
                self.ui.console.print("\n[bold]Available workflows:[/bold]")
                for w in workflows:
                    self.ui.console.print(f"  [cyan]{w}[/cyan]")
                self.ui.console.print()
            return

        if arg.strip() == "new":
            wf_dir = self.pipeline_runner.create_workflow_dir()
            self.ui.show_info(f"Created workflows directory: {wf_dir}")
            self.ui.show_info("Edit .kutty/workflows/implement-feature.yaml to customize.")
            return

        # /pipeline <name> [task_variable]
        parts = arg.split(maxsplit=1)
        name = parts[0]
        task = parts[1] if len(parts) > 1 else ""
        initial_vars = {"task": task} if task else {}

        try:
            self.pipeline_runner.run(name, initial_vars)
        except Exception as e:
            self.ui.show_error(f"Pipeline error: {e}")

    def _rebuild_index(self) -> None:
        from .index.indexer import build_index, save_index
        self.ui.show_info("Rebuilding codebase index...")
        try:
            index = build_index(self.config.working_directory)
            path = save_index(index, self.config.working_directory)
            total_syms = sum(len(v) for v in index.values())
            self.ui.show_info(f"Index built: {len(index)} files, {total_syms} symbols → {path}")
        except Exception as e:
            self.ui.show_error(f"Index error: {e}")

    def _do_compact(self, conversation: list[dict]) -> list[dict]:
        """Compaction callback used by ContextManager."""
        keep = 6
        old_messages = conversation[:-keep]
        summary_prompt = (
            "Summarize the following conversation history concisely. "
            "Preserve: key decisions, code changes, file paths, and important context.\n\n"
            + str(old_messages)
        )
        try:
            response = self.client.messages.create(
                model=self.config.model,
                max_tokens=2048,
                messages=[{"role": "user", "content": summary_prompt}],
            )
            summary = response.content[0].text
            return [
                {"role": "user", "content": f"[Conversation summary]\n{summary}"},
                {"role": "assistant", "content": "Understood. I have the context from our previous conversation."},
                *conversation[-keep:],
            ]
        except Exception:
            return conversation

    def _manual_compact(self) -> None:
        if len(self.agent.conversation) < 4:
            self.ui.show_info("Conversation is too short to compact.")
            return
        self.ui.show_info("Compacting conversation...")
        self.agent.conversation = self._do_compact(self.agent.conversation)
        self.ui.show_info(f"Compacted to {len(self.agent.conversation)} messages.")

    def _save_and_exit(self) -> None:
        if self.agent.conversation:
            path = self.session_manager.save(self.session_id, self.agent.conversation)
            self.ui.console.print(f"\n[dim]Session saved to {path}[/dim]")
        self.ui.console.print("[dim]Goodbye![/dim]")
        sys.exit(0)
