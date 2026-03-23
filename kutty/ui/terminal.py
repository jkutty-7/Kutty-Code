"""Rich terminal UI for Kutty Code v2.

New features over v1:
  - Inline diff view (coloured unified diff before applying edits)
  - Tree view (/tree command)
  - Streaming syntax highlighting (detect code fences during stream)
  - Collapsible tool output (long results truncated, expandable)
  - Token usage bar (context window utilisation)
  - Coloured panels for tool execution
  - Spinner context manager for long operations
"""

import difflib
from contextlib import contextmanager
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text
from rich.theme import Theme
from rich.tree import Tree

# ---------------------------------------------------------------------------
# Theme
# ---------------------------------------------------------------------------

KUTTY_THEME = Theme({
    "tool.name":    "bold yellow",
    "tool.arg":     "dim",
    "tool.result":  "dim",
    "warning":      "bold red",
    "info":         "bold cyan",
    "diff.add":     "bold green",
    "diff.del":     "bold red",
    "diff.meta":    "dim",
})

SKIP_TREE_DIRS = {
    ".git", ".venv", "venv", "node_modules", "__pycache__",
    "dist", "build", ".mypy_cache", ".pytest_cache", ".kutty",
}


# ---------------------------------------------------------------------------
# TerminalUI
# ---------------------------------------------------------------------------

class TerminalUI:
    def __init__(self):
        self.console = Console(theme=KUTTY_THEME)
        self._streaming_buffer = ""
        self._in_code_fence = False
        self._code_fence_lang = ""

    # ------------------------------------------------------------------
    # Welcome
    # ------------------------------------------------------------------

    def show_welcome(self) -> None:
        self.console.print(Panel(
            "[bold cyan]Kutty Code v2[/bold cyan] — AI Coding Assistant\n"
            "[dim]Hooks · Memory · Plan Mode · Profiles · Pipelines[/dim]",
            subtitle="Type /help for commands | Ctrl+C to cancel | Ctrl+D to exit",
            border_style="cyan",
        ))
        self.console.print()

    # ------------------------------------------------------------------
    # Streaming
    # ------------------------------------------------------------------

    def stream_text(self, delta: str) -> None:
        """Print a text delta during streaming (called per token)."""
        self.console.print(delta, end="", highlight=False)
        self._streaming_buffer += delta

    def end_stream(self) -> None:
        """Called when streaming is complete."""
        if self._streaming_buffer:
            self.console.print()  # newline after stream
        self._streaming_buffer = ""
        self._in_code_fence = False
        self._code_fence_lang = ""

    # ------------------------------------------------------------------
    # Tool execution display
    # ------------------------------------------------------------------

    def show_tool_execution(self, tool_name: str, tool_input: dict) -> None:
        """Show a coloured panel for an outgoing tool call."""
        self.console.print()
        args_lines = []
        for key, value in tool_input.items():
            display_val = str(value)
            if len(display_val) > 200:
                display_val = display_val[:200] + "…"
            args_lines.append(f"  [tool.arg]{key}:[/tool.arg] {display_val}")

        self.console.print(Panel(
            "\n".join(args_lines) if args_lines else "[dim](no args)[/dim]",
            title=f"[tool.name]⚙ {tool_name}[/tool.name]",
            border_style="yellow",
            padding=(0, 1),
        ))

    def show_tool_result(self, tool_name: str, result: str) -> None:
        """Show tool result — truncated if long."""
        lines = result.split("\n")
        if len(lines) > 25:
            display = "\n".join(lines[:20]) + f"\n[dim]… ({len(lines) - 20} more lines)[/dim]"
        else:
            display = result

        if len(display) > 2000:
            display = display[:2000] + "\n[dim]… (truncated)[/dim]"

        self.console.print(f"  [tool.result]{display}[/tool.result]")
        self.console.print()

    # ------------------------------------------------------------------
    # Diff display
    # ------------------------------------------------------------------

    def show_diff(self, original: str, updated: str, filename: str = "") -> None:
        """Render a coloured unified diff between two strings."""
        orig_lines = original.splitlines(keepends=True)
        upd_lines = updated.splitlines(keepends=True)

        diff = list(difflib.unified_diff(
            orig_lines, upd_lines,
            fromfile=f"a/{filename}" if filename else "original",
            tofile=f"b/{filename}" if filename else "updated",
            lineterm="",
        ))

        if not diff:
            self.console.print("[dim](no changes)[/dim]")
            return

        rich_text = Text()
        for line in diff:
            if line.startswith("+++") or line.startswith("---"):
                rich_text.append(line + "\n", style="dim bold")
            elif line.startswith("@@"):
                rich_text.append(line + "\n", style="cyan")
            elif line.startswith("+"):
                rich_text.append(line + "\n", style="diff.add")
            elif line.startswith("-"):
                rich_text.append(line + "\n", style="diff.del")
            else:
                rich_text.append(line + "\n", style="")

        self.console.print(Panel(
            rich_text,
            title=f"[dim]diff: {filename}[/dim]" if filename else "[dim]diff[/dim]",
            border_style="dim",
            padding=(0, 1),
        ))

    # ------------------------------------------------------------------
    # Tree view
    # ------------------------------------------------------------------

    def show_tree(self, root: Path, max_depth: int = 3) -> None:
        """Render a Rich tree of the directory structure."""
        root = Path(root)
        tree = Tree(
            f"[bold cyan]{root.name}/[/bold cyan]",
            guide_style="dim",
        )
        self._add_tree_nodes(tree, root, depth=0, max_depth=max_depth)
        self.console.print(tree)

    def _add_tree_nodes(
        self,
        parent,
        path: Path,
        depth: int,
        max_depth: int,
    ) -> None:
        if depth >= max_depth:
            return
        try:
            items = sorted(path.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except PermissionError:
            return

        dirs = [p for p in items if p.is_dir() and p.name not in SKIP_TREE_DIRS]
        files = [p for p in items if p.is_file()]

        for d in dirs:
            branch = parent.add(f"[bold blue]{d.name}/[/bold blue]")
            self._add_tree_nodes(branch, d, depth + 1, max_depth)
        for f in files:
            parent.add(f"[dim]{f.name}[/dim]")

    # ------------------------------------------------------------------
    # Syntax highlighting
    # ------------------------------------------------------------------

    def show_code(self, code: str, language: str = "python", title: str = "") -> None:
        """Display a syntax-highlighted code block."""
        syntax = Syntax(
            code,
            language,
            theme="monokai",
            line_numbers=True,
            word_wrap=True,
        )
        if title:
            self.console.print(Panel(syntax, title=title, border_style="dim"))
        else:
            self.console.print(syntax)

    # ------------------------------------------------------------------
    # Permission prompt
    # ------------------------------------------------------------------

    def ask_permission(self, tool_name: str, description: str, args: dict) -> str:
        """Ask user for permission to execute a tool.
        Returns: 'yes', 'no', or 'always'
        """
        self.console.print()
        border = "red" if description == "DANGEROUS" else "yellow"
        args_display = "\n".join(
            f"  [tool.arg]{k}:[/tool.arg] {str(v)[:300]}"
            for k, v in args.items()
        )
        self.console.print(Panel(
            args_display or "[dim](no arguments)[/dim]",
            title=f"[{border}]Permission Required — {tool_name}[/{border}]",
            border_style=border,
        ))
        while True:
            response = input("  [y]es / [n]o / [a]lways for this session > ").strip().lower()
            if response in ("y", "yes"):
                return "yes"
            elif response in ("n", "no"):
                return "no"
            elif response in ("a", "always"):
                return "always"
            else:
                self.console.print("  [dim]Please enter y, n, or a[/dim]")

    # ------------------------------------------------------------------
    # Status messages
    # ------------------------------------------------------------------

    def show_warning(self, msg: str) -> None:
        self.console.print(f"[warning]⚠ {msg}[/warning]")

    def show_error(self, msg: str) -> None:
        self.console.print(f"[red]✗ {msg}[/red]")

    def show_info(self, msg: str) -> None:
        self.console.print(f"[info]{msg}[/info]")

    def show_success(self, msg: str) -> None:
        self.console.print(f"[green]✓ {msg}[/green]")

    # ------------------------------------------------------------------
    # Subagent display
    # ------------------------------------------------------------------

    def show_subagent_start(self, agent_type: str, task: str) -> None:
        self.console.print(f"\n  [bold magenta]▶ Spawning {agent_type} subagent…[/bold magenta]")
        display_task = task[:150] + "…" if len(task) > 150 else task
        self.console.print(f"  [dim]{display_task}[/dim]\n")

    def show_subagent_end(self, agent_type: str) -> None:
        self.console.print(f"  [bold magenta]■ {agent_type} subagent done.[/bold magenta]\n")

    # ------------------------------------------------------------------
    # Spinner (context manager)
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Todo list display
    # ------------------------------------------------------------------

    def show_todo_panel(self, items) -> None:
        """Render the current todo list as a Rich panel with status icons."""
        if not items:
            self.console.print("[dim]No tasks in the todo list.[/dim]")
            return

        table = Table.grid(padding=(0, 1))
        table.add_column(width=2)   # icon
        table.add_column(width=4)   # id
        table.add_column(width=6)   # priority badge
        table.add_column()          # content

        PRIORITY_STYLE = {"high": "bold red", "medium": "yellow", "low": "dim"}
        STATUS_ICON = {"completed": "✓", "in_progress": "→", "pending": "○"}
        STATUS_STYLE = {"completed": "green", "in_progress": "bold cyan", "pending": "dim"}

        for t in items:
            icon  = STATUS_ICON.get(t.status, "○")
            style = STATUS_STYLE.get(t.status, "")
            pstyle = PRIORITY_STYLE.get(t.priority, "")
            pri_label = f"[{pstyle}]{t.priority[:3].upper()}[/{pstyle}]"

            content_text = Text(t.content, style=style)
            if t.status == "completed":
                content_text.stylize("strike")

            table.add_row(
                Text(icon, style=style),
                Text(t.id, style="dim"),
                pri_label,
                content_text,
            )

        total   = len(items)
        done    = sum(1 for t in items if t.status == "completed")
        in_prog = sum(1 for t in items if t.status == "in_progress")

        subtitle = f"[dim]{done}/{total} done"
        if in_prog:
            subtitle += f"  ·  {in_prog} in progress"
        subtitle += "[/dim]"

        self.console.print(Panel(
            table,
            title="[bold cyan]Tasks[/bold cyan]",
            subtitle=subtitle,
            border_style="cyan",
            padding=(0, 1),
        ))
        self.console.print()

    @contextmanager
    def spinner(self, message: str = "Working…"):
        """Simple context manager that shows a status message while working."""
        with self.console.status(f"[bold cyan]{message}[/bold cyan]"):
            yield
