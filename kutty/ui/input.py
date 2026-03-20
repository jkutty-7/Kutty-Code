"""Enhanced input handler for Kutty Code v2.

New features over v1:
  - @filename reference expansion — @src/foo.py injects file contents
  - @glob/* expansion — @src/utils/*.py injects all matching files
  - Multi-line input — Shift+Enter or trailing \\ continues on next line
  - Tab completion — slash commands, @file paths
  - Vim / Emacs keybindings — set via keybindings= config
  - Reverse history search — Ctrl+R (prompt_toolkit built-in)
  - Pipe / stdin detection — non-interactive mode for scripting
"""

import sys
from pathlib import Path

from prompt_toolkit import PromptSession
from prompt_toolkit.history import FileHistory
from prompt_toolkit.formatted_text import HTML
from prompt_toolkit.styles import Style
from prompt_toolkit.key_binding import KeyBindings, merge_key_bindings
from prompt_toolkit.key_binding.bindings.vi import load_vi_bindings
from prompt_toolkit.key_binding.bindings.emacs import load_emacs_bindings
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.filters import is_done
from prompt_toolkit.lexers import PygmentsLexer

KUTTY_STYLE = Style.from_dict({
    "prompt": "ansibrightcyan bold",
})

PROMPT_HTML = HTML('<ansibrightcyan><b>kutty&gt;</b></ansibrightcyan> ')
CONTINUE_HTML = HTML('<ansibrightcyan><b>    …&gt;</b></ansibrightcyan> ')


# ---------------------------------------------------------------------------
# Tab completer
# ---------------------------------------------------------------------------

class KuttyCompleter(Completer):
    """Tab-complete slash commands and @file paths."""

    def __init__(self, commands: list[str], working_dir: Path | None = None):
        self.commands = commands           # e.g. ["/help", "/save", "/stats", ...]
        self.working_dir = working_dir or Path.cwd()

    def get_completions(self, document, complete_event):
        text = document.text_before_cursor

        # @file path completion
        at_pos = text.rfind("@")
        if at_pos != -1:
            partial = text[at_pos + 1:]
            yield from self._complete_path(partial)
            return

        # Slash command completion (only at start of line)
        stripped = text.lstrip()
        if stripped.startswith("/"):
            partial = stripped
            for cmd in self.commands:
                if cmd.startswith(partial):
                    yield Completion(
                        cmd[len(partial):],
                        start_position=0,
                        display=cmd,
                    )
            return

    def _complete_path(self, partial: str):
        try:
            base = self.working_dir / partial
            parent = base.parent if not partial.endswith("/") else base
            prefix = base.name if not partial.endswith("/") else ""

            if not parent.exists():
                return

            for item in sorted(parent.iterdir()):
                if item.name.startswith("."):
                    continue
                if prefix and not item.name.startswith(prefix):
                    continue
                suffix = "/" if item.is_dir() else ""
                display = item.name + suffix
                replacement = display[len(prefix):]
                yield Completion(replacement, start_position=0, display=display)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# @file reference expansion
# ---------------------------------------------------------------------------

def expand_file_refs(text: str, working_dir: Path | None = None) -> str:
    """Replace @path references with file contents.

    Supports:
      @src/auth.py              — single file
      @src/utils/*.py           — glob pattern (all matching files)

    Files that don't exist or fail to read are left as-is with a note.
    """
    import re

    wd = working_dir or Path.cwd()

    def replacer(m: re.Match) -> str:
        ref = m.group(1)
        # Glob pattern
        if any(c in ref for c in ("*", "?", "[")):
            try:
                matches = sorted(wd.glob(ref))
                if not matches:
                    return f"[no files matched: @{ref}]"
                parts = []
                for p in matches[:10]:
                    try:
                        content = p.read_text(encoding="utf-8", errors="replace")
                        parts.append(
                            f"--- @{p.relative_to(wd)} ---\n{content}"
                        )
                    except Exception:
                        parts.append(f"--- @{p.relative_to(wd)} (unreadable) ---")
                return "\n\n".join(parts)
            except Exception as e:
                return f"[@{ref} error: {e}]"
        else:
            # Single file
            path = Path(ref)
            if not path.is_absolute():
                path = wd / path
            try:
                content = path.read_text(encoding="utf-8", errors="replace")
                try:
                    rel = path.relative_to(wd)
                except ValueError:
                    rel = path
                return f"--- @{rel} ---\n{content}"
            except FileNotFoundError:
                return f"[@{ref}: file not found]"
            except Exception as e:
                return f"[@{ref} error: {e}]"

    return re.sub(r"@([\w./\-*?[\]]+)", replacer, text)


# ---------------------------------------------------------------------------
# InputHandler
# ---------------------------------------------------------------------------

class InputHandler:
    def __init__(
        self,
        history_file: str = ".kutty_history",
        keybindings: str = "emacs",
        working_dir: Path | None = None,
        slash_commands: list[str] | None = None,
    ):
        self.working_dir = working_dir or Path.cwd()
        self._is_pipe = not sys.stdin.isatty()

        self.completer = KuttyCompleter(
            commands=slash_commands or [],
            working_dir=self.working_dir,
        )

        # Build key bindings
        if keybindings == "vi":
            extra_bindings = load_vi_bindings()
        else:
            extra_bindings = load_emacs_bindings()

        # Shift+Enter for multi-line continuation
        custom_kb = KeyBindings()

        @custom_kb.add("s-enter")
        def _shift_enter(event):
            event.current_buffer.insert_text("\n")

        self.session: PromptSession = PromptSession(
            history=FileHistory(history_file),
            enable_history_search=True,
            style=KUTTY_STYLE,
            completer=self.completer,
            complete_while_typing=False,
            key_bindings=merge_key_bindings([custom_kb, extra_bindings]),
            multiline=False,  # we handle multi-line via trailing backslash
        )

    def get_input(self) -> str | None:
        """Get user input. Returns None on Ctrl+D (exit), '' on Ctrl+C (cancel).

        Handles:
          - Trailing \\ for explicit line continuation
          - @file reference expansion
          - Piped stdin (non-interactive mode)
        """
        # Non-interactive / piped mode
        if self._is_pipe:
            line = sys.stdin.readline()
            return line.rstrip("\n") if line else None

        try:
            # First line
            line = self.session.prompt(PROMPT_HTML)
            if line is None:
                return None

            # Accumulate continuation lines (trailing backslash)
            parts = [line]
            while parts[-1].endswith("\\"):
                parts[-1] = parts[-1][:-1]  # strip trailing backslash
                cont = self.session.prompt(CONTINUE_HTML)
                if cont is None:
                    break
                parts.append(cont)

            text = "\n".join(parts).strip()
            if not text:
                return ""

            # Expand @file references (skip slash commands)
            if not text.startswith("/") and "@" in text:
                text = expand_file_refs(text, self.working_dir)

            return text

        except EOFError:
            return None    # Ctrl+D → exit
        except KeyboardInterrupt:
            return ""      # Ctrl+C → cancel current input

    def update_commands(self, commands: list[str]) -> None:
        """Update the tab-completion list of slash commands."""
        self.completer.commands = commands
