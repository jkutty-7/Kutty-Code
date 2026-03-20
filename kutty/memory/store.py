"""Persistent cross-session memory store for Kutty Code v2.

Facts are stored in .kutty/memory.json and injected into the system
prompt at session start so Claude remembers project-specific knowledge
across conversations.

REPL commands:
  /memory list              show all stored memories
  /memory add "fact"        add a new memory entry
  /memory forget <id>       remove an entry by its short ID
  /memory search "query"    find relevant entries
"""

import json
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path


@dataclass
class MemoryEntry:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    content: str = ""
    created: str = field(default_factory=lambda: datetime.now().isoformat())
    tags: list = field(default_factory=list)


class MemoryStore:
    def __init__(self, working_dir: Path):
        kutty_dir = Path(working_dir) / ".kutty"
        kutty_dir.mkdir(parents=True, exist_ok=True)
        self.memory_path = kutty_dir / "memory.json"
        self._entries: list[MemoryEntry] = []
        self._load()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _load(self) -> None:
        if self.memory_path.exists():
            try:
                data = json.loads(self.memory_path.read_text(encoding="utf-8"))
                self._entries = [MemoryEntry(**e) for e in data]
            except Exception:
                self._entries = []

    def _save(self) -> None:
        self.memory_path.write_text(
            json.dumps([asdict(e) for e in self._entries], indent=2),
            encoding="utf-8",
        )

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def add(self, content: str, tags: list[str] | None = None) -> MemoryEntry:
        """Store a new memory fact. Returns the created entry."""
        entry = MemoryEntry(content=content.strip(), tags=tags or [])
        self._entries.append(entry)
        self._save()
        return entry

    def forget(self, entry_id: str) -> bool:
        """Remove entry whose ID starts with entry_id. Returns True if found."""
        before = len(self._entries)
        self._entries = [e for e in self._entries if not e.id.startswith(entry_id)]
        if len(self._entries) < before:
            self._save()
            return True
        return False

    def list_all(self) -> list[MemoryEntry]:
        return list(self._entries)

    def search(self, query: str) -> list[MemoryEntry]:
        q = query.lower()
        return [e for e in self._entries if q in e.content.lower()]

    def get_all_text(self) -> str:
        """Return formatted text of all memories (for display)."""
        if not self._entries:
            return "(no memories stored)"
        return "\n".join(
            f"  [{e.id}] {e.content}  [dim]{e.created[:10]}[/dim]"
            for e in self._entries
        )

    def as_context_block(self) -> str:
        """Return memories formatted for injection into the system prompt."""
        if not self._entries:
            return ""
        # Limit to 30 most recent to avoid context bloat
        recent = self._entries[-30:]
        lines = ["## Project Memory (accumulated across sessions)"]
        for e in recent:
            lines.append(f"- {e.content}")
        return "\n".join(lines)
