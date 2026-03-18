"""Rich terminal UI for Kutty Code."""

from rich.console import Console
from rich.panel import Panel
from rich.theme import Theme

# Custom theme for Kutty Code
KUTTY_THEME = Theme({
    "tool.name": "bold yellow",
    "tool.arg": "dim",
    "tool.result": "dim",
    "warning": "bold red",
    "info": "bold cyan",
})


class TerminalUI:
    def __init__(self):
        self.console = Console(theme=KUTTY_THEME)
        self._streaming_buffer = ""

    def show_welcome(self) -> None:
        self.console.print(Panel(
            "[bold cyan]Kutty Code[/bold cyan] - AI Coding Assistant\n"
            "[dim]Built from scratch. No frameworks. Pure Python.[/dim]",
            subtitle="Type /help for commands | Ctrl+C to cancel | Ctrl+D to exit",
            border_style="cyan",
        ))
        self.console.print()

    def stream_text(self, delta: str) -> None:
        """Print a text delta during streaming. Called for each token."""
        self.console.print(delta, end="", highlight=False)
        self._streaming_buffer += delta

    def end_stream(self) -> None:
        """Called when streaming is complete."""
        if self._streaming_buffer:
            self.console.print()  # newline
        self._streaming_buffer = ""

    def show_tool_execution(self, tool_name: str, tool_input: dict) -> None:
        """Show what tool is about to execute."""
        self.console.print()
        self.console.print(f"  [tool.name]> {tool_name}[/tool.name]", highlight=False)
        for key, value in tool_input.items():
            display_val = str(value)
            if len(display_val) > 120:
                display_val = display_val[:120] + "..."
            self.console.print(f"    [tool.arg]{key}: {display_val}[/tool.arg]")

    def show_tool_result(self, tool_name: str, result: str) -> None:
        """Show tool result (truncated for display)."""
        lines = result.split("\n")
        if len(lines) > 20:
            display = "\n".join(lines[:15]) + f"\n    ... ({len(lines) - 15} more lines)"
        else:
            display = result
        if len(display) > 1500:
            display = display[:1500] + "\n    ... (truncated)"
        self.console.print(f"    [tool.result]{display}[/tool.result]")
        self.console.print()

    def ask_permission(self, tool_name: str, description: str, args: dict) -> str:
        """Ask user for permission to execute a tool.
        Returns: 'yes', 'no', or 'always'
        """
        self.console.print()
        border = "red" if description == "DANGEROUS" else "yellow"
        args_display = "\n".join(f"  {k}: {str(v)[:200]}" for k, v in args.items())
        self.console.print(Panel(
            f"[bold]{tool_name}[/bold] wants to execute:\n{args_display}",
            title=f"[{border}]Permission Required[/{border}]",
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

    def show_warning(self, msg: str) -> None:
        self.console.print(f"[warning]Warning: {msg}[/warning]")

    def show_error(self, msg: str) -> None:
        self.console.print(f"[red]Error: {msg}[/red]")

    def show_info(self, msg: str) -> None:
        self.console.print(f"[info]{msg}[/info]")

    def show_subagent_start(self, agent_type: str, task: str) -> None:
        """Show that a subagent is starting."""
        self.console.print(f"\n  [bold magenta]Spawning {agent_type} subagent...[/bold magenta]")
        display_task = task[:150] + "..." if len(task) > 150 else task
        self.console.print(f"  [dim]{display_task}[/dim]\n")

    def show_subagent_end(self, agent_type: str) -> None:
        """Show that a subagent has finished."""
        self.console.print(f"  [bold magenta]{agent_type} subagent finished.[/bold magenta]\n")
