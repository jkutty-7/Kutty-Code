"""Permission manager for Kutty Code v2.

Combines three layers:
  1. Permission profiles (safe / supervised / autonomous / ci)
  2. Tool-level PermissionLevel (SAFE / ASK / DANGEROUS)
  3. Session-level "always allow" approvals
"""

from ..tools.registry import PermissionLevel
from ..ui.terminal import TerminalUI
from .profiles import get_profile


class PermissionManager:
    """Checks permissions before tool execution."""

    def __init__(self, ui: TerminalUI, profile: str = "supervised"):
        self.ui = ui
        self._profile_overrides: dict[str, str] = get_profile(profile)
        self._session_always: set[str] = set()   # tool names auto-approved this session
        self._current_profile = profile

    # ------------------------------------------------------------------
    # Profile management
    # ------------------------------------------------------------------

    def set_profile(self, profile: str) -> None:
        """Switch to a named permission profile."""
        self._profile_overrides = get_profile(profile)
        self._current_profile = profile

    @property
    def profile(self) -> str:
        return self._current_profile

    # ------------------------------------------------------------------
    # Permission check
    # ------------------------------------------------------------------

    def check(self, tool_name: str, tool_input: dict, level: PermissionLevel) -> bool:
        """Returns True if execution is allowed, False if denied."""

        # 1. Profile override takes precedence
        override = self._profile_overrides.get(tool_name)
        if override == "deny":
            self.ui.show_warning(
                f"Tool '{tool_name}' is blocked by the '{self._current_profile}' profile."
            )
            return False
        if override == "allow":
            return True

        # 2. SAFE tools are always allowed
        if level == PermissionLevel.SAFE:
            return True

        # 3. Session-level "always" approval
        if tool_name in self._session_always:
            return True

        # 4. ASK or DANGEROUS — prompt the user
        danger_label = "DANGEROUS" if level == PermissionLevel.DANGEROUS else "WRITE"
        result = self.ui.ask_permission(tool_name, danger_label, tool_input)

        if result == "always":
            self._session_always.add(tool_name)
            return True
        return result == "yes"

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------

    def reset_session(self) -> None:
        """Clear all session-level approvals (keeps profile)."""
        self._session_always.clear()
