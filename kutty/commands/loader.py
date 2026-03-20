"""Custom slash command loader for Kutty Code v2.

Discovers .kutty/commands/*.md files and exposes them as /command-name.

Usage in REPL:
  /review-pr                     runs the review-pr.md prompt
  /fix-issue 42                  runs fix-issue.md with $ARGUMENTS = "42"

File format (.kutty/commands/review-pr.md):
  Review the current git diff against main branch.
  Check for security issues, performance problems, missing tests.
  Output a structured review with severity levels.

Parameterized commands use $ARGUMENTS:
  Fix GitHub issue #$ARGUMENTS following our coding standards.
"""

from pathlib import Path


def load_custom_commands(working_dir: Path) -> dict[str, str]:
    """Load custom commands from global and project command directories.

    Returns:
        Dict mapping command name (without leading /) to prompt template.
        Project commands override global commands with the same name.
    """
    commands: dict[str, str] = {}

    # 1. Global commands (~/.kutty/commands/)
    _load_from_dir(Path.home() / ".kutty" / "commands", commands)

    # 2. Project commands (.kutty/commands/) — override global
    _load_from_dir(working_dir / ".kutty" / "commands", commands)

    return commands


def _load_from_dir(cmd_dir: Path, commands: dict[str, str]) -> None:
    if not cmd_dir.exists():
        return
    for md_file in sorted(cmd_dir.glob("*.md")):
        name = md_file.stem  # filename without .md extension
        try:
            content = md_file.read_text(encoding="utf-8").strip()
            if content:
                commands[name] = content
        except Exception:
            pass


def expand_command(template: str, arguments: str) -> str:
    """Replace $ARGUMENTS placeholder with user-provided arguments."""
    return template.replace("$ARGUMENTS", arguments)
