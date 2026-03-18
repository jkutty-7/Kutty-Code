"""Permission manager for Kutty Code."""

from ..tools.registry import PermissionLevel
from ..ui.terminal import TerminalUI


class PermissionManager:
    """Checks permissions before tool execution. Remembers session-level approvals."""

    def __init__(self, ui: TerminalUI):
        self.ui = ui
        self._session_always: set[str] = set()  # tool names always allowed this session

    def check(self, tool_name: str, tool_input: dict, level: PermissionLevel) -> bool:
        """Returns True if execution is allowed, False if denied."""
        # SAFE tools always allowed
        if level == PermissionLevel.SAFE:
            return True

        # If user said "always" for this tool this session
        if tool_name in self._session_always:
            return True

        # ASK or DANGEROUS — prompt the user
        danger_label = "DANGEROUS" if level == PermissionLevel.DANGEROUS else "WRITE"
        result = self.ui.ask_permission(tool_name, danger_label, tool_input)

        if result == "always":
            self._session_always.add(tool_name)
            return True
        return result == "yes"

    def reset_session(self) -> None:
        """Clear all session-level approvals."""
        self._session_always.clear()
