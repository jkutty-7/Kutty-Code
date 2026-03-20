"""Memory retriever — injects relevant memories into the system prompt."""

from .store import MemoryStore


def get_memory_context(store: MemoryStore, max_entries: int = 30) -> str:
    """Return a formatted memory block for inclusion in the system prompt.

    Args:
        store: The memory store to read from.
        max_entries: Maximum number of entries to include (most recent).

    Returns:
        Empty string if no memories; otherwise a formatted block.
    """
    return store.as_context_block()
