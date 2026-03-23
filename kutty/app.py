"""KuttyApp v2 — wires all components together and runs the REPL."""

import platform
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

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
from .tools.codebase.deps import GetDependencyGraphTool
from .tools.todo import TodoWriteTool, TodoReadTool, TODO_STORE

# Agent
from .agent.loop import AgentLoop
from .agent.subagent import SubagentManager, SpawnSubagentTool, SpawnParallelSubagentsTool
from .agent.prompts import MAIN_SYSTEM_PROMPT
from .agent.context_manager import ContextManager
from .agent.pipeline import PipelineRunner

# Permissions
from .permissions.manager import PermissionManager
from .permissions.profiles import VALID_PROFILES

# UI
from .ui.terminal import TerminalUI
from .ui.input import InputHandler
from .ui.notifications import Notifier
from .ui.stats import build_stats

# Session
from .session.manager import SessionManager
from .session.checkpoint import CheckpointManager

# Context
from .context.project import load_project_context

# Hooks
from .hooks.engine import make_hooks_engine

# Commands
from .commands.loader import load_custom_commands, expand_command

# Memory
from .memory.store import MemoryStore
from .memory.retriever import get_memory_context


# ---------------------------------------------------------------------------
# Help text
# ---------------------------------------------------------------------------

HELP_TEXT = """
[bold cyan]Kutty Code v2[/bold cyan] — Commands:

[bold]Session[/bold]
  /save [name]              Save current session (optionally with a name)
  /load <id|name>           Load a saved session
  /sessions                 List saved sessions
  /sessions search <query>  Search sessions by content
  /sessions branch <id> <name>  Fork a session into a new named branch

[bold]Context & Memory[/bold]
  /context                  Show token usage and context bar
  /compact                  Summarize old conversation to free context
  /memory list              Show all persistent memories
  /memory add <fact>        Add a persistent memory
  /memory forget <id>       Remove a memory by ID
  /memory search <query>    Search memories

[bold]Checkpoints[/bold]
  /checkpoint <name>        Save a named checkpoint
  /checkpoint list          List saved checkpoints
  /rollback <name>          Restore conversation to a checkpoint

[bold]Workflow[/bold]
  /plan                     Toggle plan mode (review before writes)
  /pipeline [name] [task]   Run a named agent pipeline workflow
  /pipeline list            List available workflows
  /pipeline new             Create example workflow in .kutty/workflows/
  /watch <pattern> <instr>  Watch files and auto-run an instruction on change
  /watch stop               Stop the file watcher

[bold]Tasks[/bold]
  /todos                    Show the current task list

[bold]Project[/bold]
  /index                    Rebuild the codebase symbol index
  /tree [depth]             Show project file tree (default depth 3)

[bold]Configuration[/bold]
  /model [name]             Show or set the current model
  /profile [name]           Show or set permission profile (safe/supervised/autonomous/ci)
  /stats                    Show session statistics

[bold]Meta[/bold]
  /help                     Show this help
  /clear                    Clear conversation history
  /exit                     Save and exit

[dim]Custom commands: /command-name (from .kutty/commands/*.md)[/dim]
[dim]@file references: include @src/foo.py in your message to inject file contents[/dim]
[dim]Continuation: end a line with \\ to continue on the next line[/dim]
[dim]Ctrl+C  Cancel current operation  |  Ctrl+D  Save and exit[/dim]
"""


# ---------------------------------------------------------------------------
# KuttyApp
# ---------------------------------------------------------------------------

class KuttyApp:
    def __init__(self):
        self.config = KuttyConfig.load()
        self.client = anthropic.Anthropic(api_key=self.config.api_key)
        self.ui = TerminalUI()
        self.session_start = datetime.now()

        # Session & checkpoint management
        self.session_manager = SessionManager(self.config.session_dir)
        self.session_id = self.session_manager.new_session_id()
        self.checkpoint_manager = CheckpointManager(self.config.working_directory)

        # Persistent memory
        self.memory_store = MemoryStore(self.config.working_directory)

        # Context manager (token tracking + auto-compaction)
        self.context_manager = ContextManager()

        # Permission system (with profile)
        self.permissions = PermissionManager(
            ui=self.ui,
            profile=self.config.profile,
        )

        # Hooks engine
        self.hooks_engine = make_hooks_engine(self.config.working_directory, ui=self.ui)

        # Tool registry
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

        # Pipeline runner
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
            hooks_engine=self.hooks_engine,
        )
        self.agent.plan_mode = self.config.plan_mode

        # Wire compaction callback
        self.context_manager.set_compact_callback(self._do_compact)

        # Notifications
        self.notifier = Notifier(
            bell=self.config.notifications_bell,
            tmux=self.config.notifications_tmux,
            webhook_url=self.config.notifications_webhook,
        )

        # Custom commands
        self.custom_commands = load_custom_commands(self.config.working_directory)

        # Build system prompt (project context + memory)
        self._rebuild_system_prompt()

        # Input handler (with tab completion for all slash commands)
        all_cmds = self._all_slash_commands()
        self.input_handler = InputHandler(
            keybindings=self.config.keybindings,
            working_dir=self.config.working_directory,
            slash_commands=all_cmds,
        )

        # Watch mode state
        self._watch_thread: threading.Thread | None = None
        self._watch_stop = threading.Event()

    # ------------------------------------------------------------------
    # Tool registration
    # ------------------------------------------------------------------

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
        # Codebase intelligence
        self.tool_registry.register(GetDependencyGraphTool())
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
        # Todo list
        self.tool_registry.register(TodoWriteTool())
        self.tool_registry.register(TodoReadTool())

    # ------------------------------------------------------------------
    # System prompt
    # ------------------------------------------------------------------

    def _rebuild_system_prompt(self) -> None:
        """(Re)build the system prompt from project context + memory."""
        project_ctx = load_project_context(self.config.working_directory)
        ctx_section = f"\n## Loaded Project Context\n{project_ctx}" if project_ctx else ""

        memory_ctx = get_memory_context(self.memory_store)
        mem_section = f"\n\n{memory_ctx}" if memory_ctx else ""

        profile_note = (
            f"\n\n## Active Permission Profile: {self.config.profile}\n"
            + {
                "safe":        "You are in READ-ONLY mode. Do NOT call any write tools.",
                "supervised":  "Writes require user approval (prompt will appear).",
                "autonomous":  "Writes are auto-approved. Proceed without asking.",
                "ci":          "Full automation mode. All tools are auto-approved.",
            }.get(self.permissions.profile, "")
        )

        self.agent.set_system_prompt(
            MAIN_SYSTEM_PROMPT.format(
                working_directory=self.config.working_directory,
                platform=platform.system(),
                project_context=ctx_section + mem_section + profile_note,
            )
        )

    # ------------------------------------------------------------------
    # Permission helper
    # ------------------------------------------------------------------

    def _check_permission(self, tool_name: str, tool_input: dict, level) -> bool:
        return self.permissions.check(tool_name, tool_input, level)

    # ------------------------------------------------------------------
    # Main REPL loop
    # ------------------------------------------------------------------

    def run(self) -> None:
        self.ui.show_welcome()
        self.ui.show_info(
            f"Model: [bold]{self.config.model}[/bold]  |  "
            f"Profile: [bold]{self.permissions.profile}[/bold]  |  "
            f"Tools: {len(self.tool_registry.all_tools())}  |  "
            f"Session: {self.session_id}"
        )
        if self.agent.plan_mode:
            self.ui.show_info("Plan mode is ON — writes require approval.")
        self.ui.console.print()

        # Offer auto-resume
        self._offer_auto_resume()

        while True:
            self.notifier.notify_waiting()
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
                self.notifier.set_status("thinking…")
                self.agent.run_turn(user_input)
                # Show todo panel if tasks exist
                if not TODO_STORE.is_empty():
                    self.ui.show_todo_panel(TODO_STORE.all())
                # Show context bar after each turn
                if self.context_manager:
                    self.ui.console.print(
                        self.context_manager.context_bar(self.agent.conversation),
                        highlight=False,
                    )
                self.notifier.notify_complete()
                self.notifier.reset_status()
            except KeyboardInterrupt:
                self.ui.console.print("\n[yellow]Interrupted.[/yellow]")
                self.notifier.reset_status()
            except anthropic.APIStatusError as e:
                self.ui.show_error(f"API error {e.status_code}: {e.message}")
            except anthropic.APIConnectionError as e:
                self.ui.show_error(f"Connection error: {e}")
            except Exception as e:
                self.ui.show_error(f"Unexpected error: {type(e).__name__}: {e}")
                self.notifier.reset_status()

    # ------------------------------------------------------------------
    # Auto-resume
    # ------------------------------------------------------------------

    def _offer_auto_resume(self) -> None:
        recent = self.session_manager.most_recent()
        if not recent or recent["messages"] < 2:
            return
        self.ui.console.print(
            f"[dim]Recent session: [bold]{recent['id']}[/bold] "
            f"({recent['messages']} messages, {recent['timestamp'][:16]})[/dim]"
        )
        try:
            ans = input("  Resume? [y/N] > ").strip().lower()
            if ans in ("y", "yes"):
                conv = self.session_manager.load(recent["id"])
                if conv:
                    self.agent.conversation = conv
                    self.session_id = recent["id"]
                    self.ui.show_info(
                        f"Resumed session '{recent['id']}' ({len(conv)} messages)."
                    )
        except (EOFError, KeyboardInterrupt):
            pass
        self.ui.console.print()

    # ------------------------------------------------------------------
    # Command dispatch
    # ------------------------------------------------------------------

    def _handle_command(self, command: str) -> bool:
        """Handle a slash command. Returns True to exit the REPL."""
        parts = command.strip().split(maxsplit=1)
        cmd = parts[0].lower()
        arg = parts[1] if len(parts) > 1 else ""

        # Built-in commands
        if cmd == "/help":
            self.ui.console.print(HELP_TEXT)

        elif cmd == "/clear":
            self.agent.conversation.clear()
            self.agent.files_modified.clear()
            self.agent.tool_call_count = 0
            self.permissions.reset_session()
            self.ui.show_info("Conversation cleared.")

        elif cmd == "/save":
            if arg:
                sid, path = self.session_manager.save_named(arg, self.agent.conversation)
                self.session_id = sid
            else:
                path = self.session_manager.save(self.session_id, self.agent.conversation)
            self.ui.show_info(f"Session saved: {path}")

        elif cmd == "/load":
            if not arg:
                self.ui.show_error("Usage: /load <session_id|name>")
            else:
                conv = self.session_manager.load(arg)
                if conv is not None:
                    self.agent.conversation = conv
                    self.ui.show_info(f"Loaded session '{arg}' ({len(conv)} messages).")
                else:
                    self.ui.show_error(f"Session not found: {arg}")

        elif cmd == "/sessions":
            self._handle_sessions(arg)

        elif cmd == "/context":
            bar = self.context_manager.context_bar(self.agent.conversation)
            self.ui.console.print(bar, highlight=False)
            self.ui.console.print(f"  {self.context_manager.usage.summary()}")

        elif cmd == "/compact":
            self._manual_compact()

        elif cmd == "/model":
            if not arg:
                self.ui.show_info(f"Current model: {self.config.model}")
            else:
                self.config.model = arg
                self.ui.show_info(f"Model set to: {self.config.model}")

        elif cmd == "/profile":
            self._handle_profile(arg)

        elif cmd == "/plan":
            # Toggle or set plan mode: /plan, /plan on, /plan off
            if arg in ("on", "enable", "true"):
                self.agent.set_plan_mode(True)
            elif arg in ("off", "disable", "false"):
                self.agent.set_plan_mode(False)
            else:
                self.agent.set_plan_mode(not self.agent.plan_mode)

        elif cmd == "/memory":
            self._handle_memory(arg)

        elif cmd == "/checkpoint":
            self._handle_checkpoint(arg)

        elif cmd == "/rollback":
            self._handle_rollback(arg)

        elif cmd == "/todos":
            self.ui.show_todo_panel(TODO_STORE.all())

        elif cmd == "/index":
            self._rebuild_index()

        elif cmd == "/tree":
            depth = int(arg) if arg.isdigit() else 3
            self.ui.show_tree(self.config.working_directory, max_depth=depth)

        elif cmd == "/stats":
            self._show_stats()

        elif cmd == "/pipeline":
            self._handle_pipeline(arg)

        elif cmd == "/watch":
            self._handle_watch(arg)

        elif cmd == "/exit":
            self._save_and_exit()

        elif cmd.lstrip("/") in self.custom_commands:
            # User-defined custom command
            name = cmd.lstrip("/")
            template = self.custom_commands[name]
            prompt = expand_command(template, arg)
            self.ui.show_info(f"Running custom command: /{name}")
            try:
                self.agent.run_turn(prompt)
                if self.context_manager:
                    self.ui.console.print(
                        self.context_manager.context_bar(self.agent.conversation),
                        highlight=False,
                    )
                self.notifier.notify_complete()
            except KeyboardInterrupt:
                self.ui.console.print("\n[yellow]Interrupted.[/yellow]")

        else:
            self.ui.show_error(f"Unknown command: {cmd}. Type /help for commands.")

        return False

    # ------------------------------------------------------------------
    # /sessions sub-commands
    # ------------------------------------------------------------------

    def _handle_sessions(self, arg: str) -> None:
        parts = arg.split(maxsplit=1) if arg else []
        sub = parts[0].lower() if parts else "list"
        rest = parts[1] if len(parts) > 1 else ""

        if sub == "search":
            if not rest:
                self.ui.show_error("Usage: /sessions search <query>")
                return
            results = self.session_manager.search_sessions(rest)
            if not results:
                self.ui.show_info(f"No sessions found matching '{rest}'.")
            else:
                self.ui.console.print(f"\n[bold]Sessions matching '{rest}':[/bold]")
                for s in results:
                    self.ui.console.print(
                        f"  [cyan]{s['id']}[/cyan]  "
                        f"[dim]{s['messages']} messages  {s['timestamp'][:16]}[/dim]"
                    )
                self.ui.console.print()

        elif sub == "branch":
            branch_parts = rest.split(maxsplit=1)
            if len(branch_parts) < 2:
                self.ui.show_error("Usage: /sessions branch <source_id> <new_name>")
                return
            src_id, new_name = branch_parts
            result = self.session_manager.branch_session(src_id, new_name)
            if result:
                new_id, path = result
                self.ui.show_info(f"Branched '{src_id}' → '{new_id}' ({path})")
            else:
                self.ui.show_error(f"Session not found: {src_id}")

        else:
            # Default: list all sessions
            sessions = self.session_manager.list_sessions()
            if not sessions:
                self.ui.show_info("No saved sessions.")
            else:
                self.ui.console.print("\n[bold]Saved sessions:[/bold]")
                for s in sessions:
                    self.ui.console.print(
                        f"  [cyan]{s['id']}[/cyan]  "
                        f"[dim]{s['messages']} messages  {s['timestamp'][:16]}[/dim]"
                    )
                self.ui.console.print()

    # ------------------------------------------------------------------
    # /profile
    # ------------------------------------------------------------------

    def _handle_profile(self, arg: str) -> None:
        if not arg:
            self.ui.show_info(
                f"Current profile: [bold]{self.permissions.profile}[/bold]  "
                f"(valid: {', '.join(VALID_PROFILES)})"
            )
            return
        if arg not in VALID_PROFILES:
            self.ui.show_error(
                f"Unknown profile '{arg}'. Valid: {', '.join(VALID_PROFILES)}"
            )
            return
        self.permissions.set_profile(arg)
        self._rebuild_system_prompt()
        self.ui.show_info(f"Permission profile set to: [bold]{arg}[/bold]")

    # ------------------------------------------------------------------
    # /memory sub-commands
    # ------------------------------------------------------------------

    def _handle_memory(self, arg: str) -> None:
        parts = arg.split(maxsplit=1) if arg else []
        sub = parts[0].lower() if parts else "list"
        rest = parts[1].strip() if len(parts) > 1 else ""

        if sub == "list":
            self.ui.console.print("\n[bold]Persistent memories:[/bold]")
            self.ui.console.print(self.memory_store.get_all_text())
            self.ui.console.print()

        elif sub == "add":
            if not rest:
                self.ui.show_error("Usage: /memory add <fact>")
                return
            entry = self.memory_store.add(rest)
            self._rebuild_system_prompt()  # inject new memory
            self.ui.show_info(f"Memory saved: [{entry.id}] {entry.content}")

        elif sub == "forget":
            if not rest:
                self.ui.show_error("Usage: /memory forget <id>")
                return
            if self.memory_store.forget(rest):
                self._rebuild_system_prompt()
                self.ui.show_info(f"Memory [{rest}] removed.")
            else:
                self.ui.show_error(f"No memory found with ID starting with '{rest}'.")

        elif sub == "search":
            if not rest:
                self.ui.show_error("Usage: /memory search <query>")
                return
            results = self.memory_store.search(rest)
            if not results:
                self.ui.show_info(f"No memories matching '{rest}'.")
            else:
                self.ui.console.print(f"\n[bold]Memories matching '{rest}':[/bold]")
                for e in results:
                    self.ui.console.print(f"  [{e.id}] {e.content}")
                self.ui.console.print()
        else:
            self.ui.show_error(
                "Usage: /memory list | /memory add <fact> | "
                "/memory forget <id> | /memory search <query>"
            )

    # ------------------------------------------------------------------
    # /checkpoint and /rollback
    # ------------------------------------------------------------------

    def _handle_checkpoint(self, arg: str) -> None:
        parts = arg.split(maxsplit=1) if arg else []
        sub = parts[0].lower() if parts else ""

        if sub == "list":
            checkpoints = self.checkpoint_manager.list_all()
            if not checkpoints:
                self.ui.show_info("No checkpoints saved.")
            else:
                self.ui.console.print("\n[bold]Checkpoints:[/bold]")
                for cp in checkpoints:
                    self.ui.console.print(
                        f"  [cyan]{cp['name']}[/cyan]  "
                        f"[dim]{cp['message_count']} messages  {cp['created'][:16]}[/dim]"
                    )
                self.ui.console.print()
        elif not sub:
            self.ui.show_error("Usage: /checkpoint <name> | /checkpoint list")
        else:
            name = sub
            # Get current git SHA for reference
            git_sha = self._get_current_git_sha()
            self.checkpoint_manager.save(name, self.agent.conversation, git_sha)
            self.ui.show_info(
                f"Checkpoint '[bold]{name}[/bold]' saved "
                f"({len(self.agent.conversation)} messages"
                + (f", git: {git_sha[:8]}" if git_sha else "")
                + ")"
            )

    def _handle_rollback(self, name: str) -> None:
        if not name:
            self.ui.show_error("Usage: /rollback <checkpoint_name>")
            return
        conv = self.checkpoint_manager.load(name)
        if conv is None:
            self.ui.show_error(f"Checkpoint not found: '{name}'")
            return

        git_sha = self.checkpoint_manager.get_git_sha(name)
        self.agent.conversation = conv
        self.ui.show_info(
            f"Conversation rolled back to checkpoint '[bold]{name}[/bold]' "
            f"({len(conv)} messages)."
        )
        if git_sha:
            self.ui.show_info(
                f"The checkpoint was made at git commit {git_sha[:8]}. "
                f"Run 'git reset --hard {git_sha[:8]}' manually to also roll back file changes."
            )

    def _get_current_git_sha(self) -> str:
        import subprocess
        try:
            result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                capture_output=True, text=True,
                cwd=str(self.config.working_directory),
            )
            return result.stdout.strip() if result.returncode == 0 else ""
        except Exception:
            return ""

    # ------------------------------------------------------------------
    # /stats
    # ------------------------------------------------------------------

    def _show_stats(self) -> None:
        ctx_pct = min(100, int(
            self.context_manager.estimate_tokens(self.agent.conversation)
            / self.context_manager.max_tokens * 100
        ))
        panel = build_stats(
            usage=self.context_manager.usage,
            session_id=self.session_id,
            session_start=self.session_start,
            tool_calls=self.agent.tool_call_count,
            files_modified=len(self.agent.files_modified),
            model=self.config.model,
            context_pct=ctx_pct,
        )
        self.ui.console.print(panel)

    # ------------------------------------------------------------------
    # /watch
    # ------------------------------------------------------------------

    def _handle_watch(self, arg: str) -> None:
        if arg.strip() == "stop":
            self._stop_watch()
            return

        parts = arg.split(maxsplit=1)
        if len(parts) < 2:
            self.ui.show_error(
                "Usage: /watch <glob_pattern> <instruction>\n"
                "Example: /watch 'src/**/*.test.ts' 'Run the changed test and fix failures'"
            )
            return

        pattern, instruction = parts[0], parts[1]
        self._start_watch(pattern, instruction)

    def _start_watch(self, pattern: str, instruction: str) -> None:
        if self._watch_thread and self._watch_thread.is_alive():
            self.ui.show_warning("Watch mode already active. Use '/watch stop' to stop it first.")
            return

        self._watch_stop.clear()
        self.ui.show_info(f"Watching '{pattern}' — will run: {instruction[:80]}")

        def _watch_loop():
            import glob as glob_mod
            wd = self.config.working_directory
            interval = self.config.watch_poll_interval

            # Snapshot initial mtimes
            def get_mtimes():
                mtimes = {}
                for p in wd.glob(pattern):
                    try:
                        mtimes[str(p)] = p.stat().st_mtime
                    except Exception:
                        pass
                return mtimes

            prev = get_mtimes()

            while not self._watch_stop.is_set():
                time.sleep(interval)
                curr = get_mtimes()

                changed = [
                    p for p, mt in curr.items()
                    if mt != prev.get(p, mt - 1)
                ]
                # Also detect new files
                new_files = [p for p in curr if p not in prev]
                changed += new_files

                if changed:
                    self.ui.show_info(
                        f"[watch] Changed: {', '.join(Path(p).name for p in changed[:5])}"
                    )
                    try:
                        self.agent.run_turn(
                            f"[Watch triggered by file change: {changed}]\n{instruction}"
                        )
                    except Exception as e:
                        self.ui.show_error(f"Watch error: {e}")
                    prev = get_mtimes()
                else:
                    prev = curr

        self._watch_thread = threading.Thread(target=_watch_loop, daemon=True)
        self._watch_thread.start()
        self.ui.show_info("Watch mode started. Type '/watch stop' to stop.")

    def _stop_watch(self) -> None:
        if self._watch_thread and self._watch_thread.is_alive():
            self._watch_stop.set()
            self._watch_thread.join(timeout=3)
            self.ui.show_info("Watch mode stopped.")
        else:
            self.ui.show_info("Watch mode is not running.")

    # ------------------------------------------------------------------
    # /index
    # ------------------------------------------------------------------

    def _rebuild_index(self) -> None:
        from .index.indexer import build_index, save_index
        self.ui.show_info("Rebuilding codebase index…")
        try:
            with self.ui.spinner("Indexing…"):
                index = build_index(self.config.working_directory)
            path = save_index(index, self.config.working_directory)
            total_syms = sum(len(v) for v in index.values())
            self.ui.show_info(
                f"Index built: {len(index)} files, {total_syms} symbols → {path}"
            )
        except Exception as e:
            self.ui.show_error(f"Index error: {e}")

    # ------------------------------------------------------------------
    # /pipeline
    # ------------------------------------------------------------------

    def _handle_pipeline(self, arg: str) -> None:
        if not arg or arg.strip() in ("", "list"):
            workflows = self.pipeline_runner.list_workflows()
            if not workflows:
                self.ui.show_info(
                    "No workflows found. Run '/pipeline new' to create the directory."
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
            return

        parts = arg.split(maxsplit=1)
        name = parts[0]
        task = parts[1] if len(parts) > 1 else ""
        try:
            self.pipeline_runner.run(name, {"task": task} if task else {})
        except Exception as e:
            self.ui.show_error(f"Pipeline error: {e}")

    # ------------------------------------------------------------------
    # Compaction
    # ------------------------------------------------------------------

    def _do_compact(self, conversation: list[dict]) -> list[dict]:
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
                {"role": "user",      "content": f"[Conversation summary]\n{summary}"},
                {"role": "assistant", "content": "Understood. I have the context from our previous conversation."},
                *conversation[-keep:],
            ]
        except Exception:
            return conversation

    def _manual_compact(self) -> None:
        if len(self.agent.conversation) < 4:
            self.ui.show_info("Conversation is too short to compact.")
            return
        self.ui.show_info("Compacting conversation…")
        self.agent.conversation = self._do_compact(self.agent.conversation)
        self.ui.show_info(f"Compacted to {len(self.agent.conversation)} messages.")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _all_slash_commands(self) -> list[str]:
        """Return all slash command names for tab completion."""
        builtin = [
            "/help", "/clear", "/save", "/load", "/sessions", "/context",
            "/compact", "/model", "/profile", "/plan", "/memory", "/checkpoint",
            "/rollback", "/todos", "/index", "/tree", "/stats", "/pipeline", "/watch", "/exit",
        ]
        custom = [f"/{name}" for name in self.custom_commands.keys()]
        return sorted(set(builtin + custom))

    def _save_and_exit(self) -> None:
        self._stop_watch()
        if self.agent.conversation:
            path = self.session_manager.save(self.session_id, self.agent.conversation)
            self.ui.console.print(f"\n[dim]Session saved to {path}[/dim]")
        self.ui.console.print("[dim]Goodbye![/dim]")
        sys.exit(0)
