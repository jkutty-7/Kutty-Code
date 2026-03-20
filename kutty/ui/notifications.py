"""Terminal notifications for Kutty Code v2.

Supported notification channels:
  - Terminal bell (\a)        — works with any terminal emulator's notification
  - tmux window title         — set KUTTY_TMUX=1 or config: notifications.tmux: true
  - Webhook (Slack / Discord) — config: notifications.webhook_url: "https://..."
"""

import json
import os
import subprocess
import sys
import urllib.request


class Notifier:
    def __init__(
        self,
        bell: bool = True,
        tmux: bool = False,
        webhook_url: str = "",
    ):
        self.bell = bell
        self.tmux = tmux
        self.webhook_url = webhook_url
        # Auto-detect tmux from environment
        self._in_tmux = bool(os.getenv("TMUX"))

    # ------------------------------------------------------------------
    # Public notifications
    # ------------------------------------------------------------------

    def notify_complete(self, message: str = "Task complete") -> None:
        """Notify when a long-running task finishes."""
        if self.bell:
            self._ring_bell()
        if self.tmux and self._in_tmux:
            self._set_tmux_title("kutty: done ✓")
        if self.webhook_url:
            self._send_webhook(f"✓ {message}")

    def notify_waiting(self) -> None:
        """Notify when Kutty is waiting for user input."""
        if self.bell:
            self._ring_bell()
        if self.tmux and self._in_tmux:
            self._set_tmux_title("kutty: awaiting input")

    def set_status(self, status: str) -> None:
        """Update the tmux window title with the current status."""
        if self.tmux and self._in_tmux:
            self._set_tmux_title(f"kutty: {status}")

    def reset_status(self) -> None:
        """Reset tmux window title to default."""
        if self.tmux and self._in_tmux:
            self._set_tmux_title("kutty")

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _ring_bell(self) -> None:
        sys.stdout.write("\a")
        sys.stdout.flush()

    def _set_tmux_title(self, title: str) -> None:
        try:
            subprocess.run(
                ["tmux", "rename-window", title],
                capture_output=True,
                timeout=2,
            )
        except Exception:
            pass

    def _send_webhook(self, message: str) -> None:
        if not self.webhook_url:
            return
        try:
            payload = json.dumps({"text": f"Kutty Code: {message}"}).encode()
            req = urllib.request.Request(
                self.webhook_url,
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(req, timeout=5)
        except Exception:
            pass
