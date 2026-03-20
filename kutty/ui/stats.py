"""Stats dashboard for Kutty Code v2.

Displayed with /stats command. Shows:
  - Session info (ID, model, started)
  - Token usage (input, output, total, estimated cost)
  - Activity (tool calls, files modified)
  - Context window utilisation
"""

from datetime import datetime
from rich.panel import Panel
from rich.table import Table
from rich.console import Console


# Claude pricing (USD per million tokens) — update as pricing changes
MODEL_PRICING: dict[str, tuple[float, float]] = {
    "claude-opus":    (15.0, 75.0),
    "claude-sonnet":  (3.0,  15.0),
    "claude-haiku":   (0.25, 1.25),
}


def _price_for_model(model: str) -> tuple[float, float]:
    """Return (input_price_per_M, output_price_per_M) for a model name."""
    model_lower = model.lower()
    for key, pricing in MODEL_PRICING.items():
        if key in model_lower:
            return pricing
    return (3.0, 15.0)  # default to sonnet pricing


def build_stats(
    usage,                  # TokenUsage from context_manager
    session_id: str,
    session_start: datetime,
    tool_calls: int,
    files_modified: int,
    model: str,
    context_pct: int,       # 0–100
) -> Panel:
    """Build a rich Panel with the stats dashboard."""
    in_price, out_price = _price_for_model(model)
    cost = (
        usage.session_input / 1_000_000 * in_price
        + usage.session_output / 1_000_000 * out_price
    )

    duration = datetime.now() - session_start
    hours, rem = divmod(int(duration.total_seconds()), 3600)
    mins, secs = divmod(rem, 60)
    duration_str = f"{hours}h {mins}m {secs}s" if hours else f"{mins}m {secs}s"

    # Context bar
    bar_len = 24
    filled = int(bar_len * context_pct / 100)
    bar = "█" * filled + "░" * (bar_len - filled)
    ctx_color = "green" if context_pct < 60 else "yellow" if context_pct < 80 else "red"

    lines = [
        f"[bold]Session[/bold]  {session_id}",
        f"[bold]Model[/bold]    {model}",
        f"[bold]Duration[/bold] {duration_str}",
        "",
        "[bold]Token Usage[/bold]",
        f"  Input tokens   {usage.session_input:>10,}",
        f"  Output tokens  {usage.session_output:>10,}",
        f"  Total          {usage.session_total:>10,}",
        f"  Est. cost      [green]${cost:>9.4f}[/green]",
        "",
        "[bold]Activity[/bold]",
        f"  Tool calls     {tool_calls:>10,}",
        f"  Files modified {files_modified:>10,}",
        "",
        f"[bold]Context[/bold]  [{ctx_color}][{bar}][/{ctx_color}] {context_pct}%",
    ]

    content = "\n".join(lines)
    return Panel(
        content,
        title="[bold cyan]Session Stats[/bold cyan]",
        border_style="cyan",
    )
