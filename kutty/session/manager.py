"""Session management for Kutty Code v2.

Enhancements over v1:
  - Named sessions: /save my-feature
  - Session search: /sessions search "auth"
  - Session metadata: branch, files modified, tool calls, duration
  - Auto-resume: offer to resume last session for this working directory
  - Session branching: /sessions branch <id> <new-name>
"""

import json
import uuid
from pathlib import Path
from datetime import datetime


class SessionManager:
    def __init__(self, session_dir: Path):
        self.session_dir = Path(session_dir)
        self.session_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # ID generation
    # ------------------------------------------------------------------

    def new_session_id(self) -> str:
        """Generate a unique timestamped session ID."""
        return datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]

    def named_id(self, name: str) -> str:
        """Sanitize a user-provided name and append a short timestamp."""
        safe = "".join(c if c.isalnum() or c in "-_" else "-" for c in name)
        safe = safe.strip("-")[:40]
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{safe}_{ts}"

    # ------------------------------------------------------------------
    # Save / Load
    # ------------------------------------------------------------------

    def save(
        self,
        session_id: str,
        conversation: list[dict],
        metadata: dict | None = None,
    ) -> Path:
        data = {
            "session_id": session_id,
            "timestamp": datetime.now().isoformat(),
            "metadata": metadata or {},
            "conversation": conversation,
        }
        path = self.session_dir / f"{session_id}.json"
        path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        return path

    def save_named(
        self,
        name: str,
        conversation: list[dict],
        metadata: dict | None = None,
    ) -> tuple[str, Path]:
        """Save with a human-readable name. Returns (session_id, path)."""
        sid = self.named_id(name)
        path = self.save(sid, conversation, metadata)
        return sid, path

    def load(self, session_id: str) -> list[dict] | None:
        """Load conversation by exact session_id or by prefix/name match."""
        # Try exact match first
        exact = self.session_dir / f"{session_id}.json"
        if exact.exists():
            return self._read_conversation(exact)

        # Try prefix / fuzzy match (helpful for short IDs or partial names)
        matches = [
            f for f in self.session_dir.glob("*.json")
            if f.stem.startswith(session_id) or session_id in f.stem
        ]
        if len(matches) == 1:
            return self._read_conversation(matches[0])
        if len(matches) > 1:
            # Return the most recently modified
            matches.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            return self._read_conversation(matches[0])

        return None

    def _read_conversation(self, path: Path) -> list[dict] | None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data["conversation"]
        except Exception:
            return None

    # ------------------------------------------------------------------
    # List & Search
    # ------------------------------------------------------------------

    def list_sessions(self) -> list[dict]:
        """Return metadata for all saved sessions, newest first."""
        sessions = []
        for f in sorted(
            self.session_dir.glob("*.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        ):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                sessions.append({
                    "id": data.get("session_id", f.stem),
                    "timestamp": data.get("timestamp", ""),
                    "messages": len(data.get("conversation", [])),
                    "metadata": data.get("metadata", {}),
                })
            except Exception:
                continue
        return sessions

    def search_sessions(self, query: str) -> list[dict]:
        """Search session message content for a query string."""
        query_lower = query.lower()
        results = []
        for f in sorted(
            self.session_dir.glob("*.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        ):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                conv = data.get("conversation", [])
                # Check message content
                found = False
                for msg in conv:
                    content = msg.get("content", "")
                    if isinstance(content, str) and query_lower in content.lower():
                        found = True
                        break
                    elif isinstance(content, list):
                        for block in content:
                            if isinstance(block, dict):
                                text = block.get("text", "") or block.get("content", "")
                                if isinstance(text, str) and query_lower in text.lower():
                                    found = True
                                    break
                if found:
                    results.append({
                        "id": data.get("session_id", f.stem),
                        "timestamp": data.get("timestamp", ""),
                        "messages": len(conv),
                    })
            except Exception:
                continue
        return results

    def branch_session(self, source_id: str, new_name: str) -> tuple[str, Path] | None:
        """Fork an existing session under a new name. Returns (new_id, path) or None."""
        conv = self.load(source_id)
        if conv is None:
            return None
        new_id, path = self.save_named(new_name, conv, metadata={"branched_from": source_id})
        return new_id, path

    # ------------------------------------------------------------------
    # Auto-resume
    # ------------------------------------------------------------------

    def most_recent(self) -> dict | None:
        """Return metadata of the most recently modified session, or None."""
        sessions = self.list_sessions()
        return sessions[0] if sessions else None
