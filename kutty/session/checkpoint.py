"""Named conversation checkpoints for Kutty Code v2.

Checkpoints save the conversation state at a named point in time.
Combined with git, they allow rolling back both conversation and file changes.

REPL commands:
  /checkpoint <name>         save a checkpoint
  /checkpoint list           list all checkpoints
  /rollback <name>           restore conversation to a checkpoint
                             (optionally also resets git to that point)
"""

import json
from datetime import datetime
from pathlib import Path


class CheckpointManager:
    def __init__(self, working_dir: Path):
        kutty_dir = Path(working_dir) / ".kutty"
        kutty_dir.mkdir(parents=True, exist_ok=True)
        self.checkpoints_file = kutty_dir / "checkpoints.json"
        self._checkpoints: dict[str, dict] = {}
        self._load()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _load(self) -> None:
        if self.checkpoints_file.exists():
            try:
                self._checkpoints = json.loads(
                    self.checkpoints_file.read_text(encoding="utf-8")
                )
            except Exception:
                self._checkpoints = {}

    def _save(self) -> None:
        self.checkpoints_file.write_text(
            json.dumps(self._checkpoints, indent=2, default=str),
            encoding="utf-8",
        )

    # ------------------------------------------------------------------
    # Checkpoint operations
    # ------------------------------------------------------------------

    def save(self, name: str, conversation: list[dict], git_sha: str = "") -> None:
        """Save a named checkpoint."""
        self._checkpoints[name] = {
            "name": name,
            "created": datetime.now().isoformat(),
            "git_sha": git_sha,
            "message_count": len(conversation),
            "conversation": conversation,
        }
        self._save()

    def load(self, name: str) -> list[dict] | None:
        """Restore conversation from a named checkpoint."""
        entry = self._checkpoints.get(name)
        if entry:
            return entry.get("conversation", [])
        return None

    def get_git_sha(self, name: str) -> str:
        """Get the git SHA recorded at checkpoint time."""
        entry = self._checkpoints.get(name)
        return entry.get("git_sha", "") if entry else ""

    def list_all(self) -> list[dict]:
        """Return all checkpoint summaries (without conversation data)."""
        return [
            {
                "name": v["name"],
                "created": v["created"],
                "message_count": v["message_count"],
                "git_sha": v.get("git_sha", ""),
            }
            for v in self._checkpoints.values()
        ]

    def delete(self, name: str) -> bool:
        if name in self._checkpoints:
            del self._checkpoints[name]
            self._save()
            return True
        return False
