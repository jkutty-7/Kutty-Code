"""Project context loader — reads .kutty/context.md hierarchy.

Mirrors Claude Code's CLAUDE.md system. Loads context from:
  ~/.kutty/context.md   (global)
  .kutty/context.md     (project root)
"""

from pathlib import Path


def load_project_context(working_dir: Path) -> str:
    """Load and merge context files from global → project hierarchy."""
    sections = []

    # Global context
    global_ctx = Path.home() / ".kutty" / "context.md"
    if global_ctx.exists():
        try:
            text = global_ctx.read_text(encoding="utf-8").strip()
            if text:
                sections.append(f"## Global Context\n{text}")
        except Exception:
            pass

    # Project context
    project_ctx = working_dir / ".kutty" / "context.md"
    if project_ctx.exists():
        try:
            text = project_ctx.read_text(encoding="utf-8").strip()
            if text:
                sections.append(f"## Project Context\n{text}")
        except Exception:
            pass

    if not sections:
        return ""

    return "\n\n".join(sections)


def create_default_context(working_dir: Path) -> Path:
    """Create a starter .kutty/context.md in the working directory."""
    kutty_dir = working_dir / ".kutty"
    kutty_dir.mkdir(exist_ok=True)
    ctx_file = kutty_dir / "context.md"
    if not ctx_file.exists():
        ctx_file.write_text(
            "# Project Context\n\n"
            "<!-- Add your project-specific notes here. Kutty reads this on every session. -->\n\n"
            "## Architecture\n\n"
            "## Coding Standards\n\n"
            "## Build & Test Commands\n\n"
            "## Notes\n",
            encoding="utf-8",
        )
    return ctx_file
