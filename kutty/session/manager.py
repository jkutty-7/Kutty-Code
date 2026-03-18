"""Session management for Kutty Code — save and load conversations."""

import json
import uuid
from pathlib import Path
from datetime import datetime


class SessionManager:
    def __init__(self, session_dir: Path):
        self.session_dir = Path(session_dir)
        self.session_dir.mkdir(parents=True, exist_ok=True)

    def new_session_id(self) -> str:
        return datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]

    def save(self, session_id: str, conversation: list[dict], metadata: dict = None) -> Path:
        data = {
            "session_id": session_id,
            "timestamp": datetime.now().isoformat(),
            "metadata": metadata or {},
            "conversation": conversation,
        }
        path = self.session_dir / f"{session_id}.json"
        path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        return path

    def load(self, session_id: str) -> list[dict] | None:
        path = self.session_dir / f"{session_id}.json"
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data["conversation"]
        except Exception:
            return None

    def list_sessions(self) -> list[dict]:
        sessions = []
        for f in sorted(self.session_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                sessions.append({
                    "id": data.get("session_id", f.stem),
                    "timestamp": data.get("timestamp", ""),
                    "messages": len(data.get("conversation", [])),
                })
            except Exception:
                continue
        return sessions
