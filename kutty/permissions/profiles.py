"""Permission profiles for Kutty Code v2.

Pre-defined permission sets:
  safe        — read-only exploration, no writes
  supervised  — default, ask before writes (ASK-level tools require confirmation)
  autonomous  — auto-approve all except truly dangerous (bash)
  ci          — full auto-approve, for CI/CD pipelines

Usage:
  kutty --profile autonomous
  /profile safe

Profile overrides are applied on top of the default PermissionLevel system.
"deny"  → always block the tool, regardless of level
"allow" → skip the permission prompt, auto-approve
(absent) → use the tool's default PermissionLevel
"""

# Maps profile name → { tool_name → "allow" | "deny" }
PROFILES: dict[str, dict[str, str]] = {
    "safe": {
        # Deny all write/execute tools
        "write_file":    "deny",
        "edit_file":     "deny",
        "multi_edit":    "deny",
        "bash":          "deny",
        "git_commit":    "deny",
        "git_branch":    "deny",
        "git_stash":     "deny",
        "run_tests":     "deny",
        "notebook_edit": "deny",
    },
    "supervised": {
        # Default behaviour — no overrides, use each tool's PermissionLevel
    },
    "autonomous": {
        # Auto-approve all ASK-level tools; bash still requires confirmation
        "write_file":    "allow",
        "edit_file":     "allow",
        "multi_edit":    "allow",
        "run_tests":     "allow",
        "git_commit":    "allow",
        "git_branch":    "allow",
        "git_stash":     "allow",
        # bash remains at its DANGEROUS level (explicit prompt each time)
    },
    "ci": {
        # Full auto-approve for CI/CD pipelines
        "write_file":    "allow",
        "edit_file":     "allow",
        "multi_edit":    "allow",
        "run_tests":     "allow",
        "bash":          "allow",
        "git_commit":    "allow",
        "git_branch":    "allow",
        "git_stash":     "allow",
    },
}

VALID_PROFILES = list(PROFILES.keys())


def get_profile(name: str) -> dict[str, str]:
    """Return the override dict for a named profile. Defaults to 'supervised'."""
    return PROFILES.get(name, PROFILES["supervised"])
