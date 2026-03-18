"""Input handler for Kutty Code using prompt_toolkit."""

from pathlib import Path
from prompt_toolkit import PromptSession
from prompt_toolkit.history import FileHistory
from prompt_toolkit.formatted_text import HTML
from prompt_toolkit.styles import Style

KUTTY_STYLE = Style.from_dict({
    "prompt": "ansibrightcyan bold",
})

PROMPT_HTML = HTML('<ansibrightcyan><b>kutty&gt;</b></ansibrightcyan> ')


class InputHandler:
    def __init__(self, history_file: str = ".kutty_history"):
        self.session: PromptSession = PromptSession(
            history=FileHistory(history_file),
            enable_history_search=True,
            style=KUTTY_STYLE,
        )

    def get_input(self) -> str | None:
        """Get user input. Returns None on Ctrl+D (exit), '' on Ctrl+C (cancel)."""
        try:
            text = self.session.prompt(PROMPT_HTML)
            return text.strip() if text else ""
        except EOFError:
            return None   # Ctrl+D → exit
        except KeyboardInterrupt:
            return ""     # Ctrl+C → cancel current input, keep running
