"""Context window manager — tracks token budget and auto-compacts conversations."""

import json
from dataclasses import dataclass, field


# Rough estimate: 1 token ≈ 4 characters
CHARS_PER_TOKEN = 4
# Compact when conversation exceeds this many estimated tokens
AUTO_COMPACT_THRESHOLD = 60_000   # ~75% of 80k context
# Always keep this many recent messages intact
KEEP_RECENT_MESSAGES = 8


@dataclass
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    session_input: int = 0
    session_output: int = 0

    def add(self, input_t: int, output_t: int) -> None:
        self.input_tokens = input_t
        self.output_tokens = output_t
        self.session_input += input_t
        self.session_output += output_t

    @property
    def session_total(self) -> int:
        return self.session_input + self.session_output

    def summary(self) -> str:
        return (
            f"Last turn: {self.input_tokens:,} in / {self.output_tokens:,} out  |  "
            f"Session total: {self.session_total:,} tokens"
        )


class ContextManager:
    """Tracks token budget and triggers compaction when needed."""

    def __init__(self, max_tokens: int = 80_000):
        self.max_tokens = max_tokens
        self.usage = TokenUsage()
        self._compact_callback = None  # set by AgentLoop

    def set_compact_callback(self, fn) -> None:
        """Callback: fn(conversation) -> compacted_conversation"""
        self._compact_callback = fn

    def record_usage(self, input_tokens: int, output_tokens: int) -> None:
        self.usage.add(input_tokens, output_tokens)

    def estimate_tokens(self, conversation: list[dict]) -> int:
        """Rough token estimate from conversation size."""
        total_chars = len(json.dumps(conversation, default=str))
        return total_chars // CHARS_PER_TOKEN

    def should_compact(self, conversation: list[dict]) -> bool:
        estimated = self.estimate_tokens(conversation)
        return estimated > AUTO_COMPACT_THRESHOLD

    def compact_if_needed(self, conversation: list[dict]) -> tuple[list[dict], bool]:
        """Returns (possibly_compacted_conversation, was_compacted)."""
        if not self.should_compact(conversation):
            return conversation, False
        if self._compact_callback:
            compacted = self._compact_callback(conversation)
            return compacted, True
        return conversation, False

    def context_bar(self, conversation: list[dict]) -> str:
        """Compact one-line status showing context usage."""
        estimated = self.estimate_tokens(conversation)
        pct = min(100, int(estimated / self.max_tokens * 100))
        bar_len = 20
        filled = int(bar_len * pct / 100)
        bar = "#" * filled + "." * (bar_len - filled)
        color = "green" if pct < 60 else "yellow" if pct < 80 else "red"
        return f"[{color}][{bar}] {pct}% context ({estimated:,} tokens est.)[/{color}]"
