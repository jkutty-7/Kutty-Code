"""Configuration management for Kutty Code v2.

Resolution order (later overrides earlier):
  1. Built-in defaults
  2. ~/.kutty/config.yaml     (global user config)
  3. .kutty/config.yaml       (project config)
  4. KUTTY_* environment vars
  5. CLI flags (passed via load(cli_overrides=...))

Example .kutty/config.yaml:
  model: claude-opus-4-6
  profile: autonomous
  max_tokens: 16384
  notifications:
    bell: true
    tmux: true
    webhook_url: "https://hooks.slack.com/..."
  keybindings: vi
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False

# ------------------------------------------------------------------
# Built-in defaults
# ------------------------------------------------------------------

DEFAULTS: dict[str, Any] = {
    "model": "claude-sonnet-4-20250514",
    "max_tokens": 8192,
    "max_iterations": 50,
    "temperature": 0.0,
    "profile": "supervised",      # safe | supervised | autonomous | ci
    "session_dir": "sessions",
    "auto_index": True,
    "plan_mode": False,
    "keybindings": "emacs",       # emacs | vi
    "notifications": {
        "bell": True,
        "tmux": False,
        "webhook_url": "",
    },
    "watch": {
        "poll_interval": 1.0,     # seconds between file-change checks
    },
}


# ------------------------------------------------------------------
# Config dataclass
# ------------------------------------------------------------------

@dataclass
class KuttyConfig:
    api_key: str = ""
    model: str = "claude-sonnet-4-20250514"
    max_tokens: int = 8192
    max_iterations: int = 50
    temperature: float = 0.0
    profile: str = "supervised"
    session_dir: Path = field(default_factory=lambda: Path("sessions"))
    working_directory: Path = field(default_factory=Path.cwd)
    auto_index: bool = True
    plan_mode: bool = False
    keybindings: str = "emacs"
    # Notifications
    notifications_bell: bool = True
    notifications_tmux: bool = False
    notifications_webhook: str = ""
    # Watch mode
    watch_poll_interval: float = 1.0

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------

    @classmethod
    def load(
        cls,
        working_dir: Path | None = None,
        cli_overrides: dict[str, Any] | None = None,
    ) -> "KuttyConfig":
        load_dotenv()
        wd = Path(working_dir) if working_dir else Path.cwd()

        # Start with built-in defaults
        cfg: dict[str, Any] = _deep_copy(DEFAULTS)

        # Layer 2: global config
        global_path = Path.home() / ".kutty" / "config.yaml"
        _deep_update(cfg, _load_yaml(global_path))

        # Layer 3: project config
        project_path = wd / ".kutty" / "config.yaml"
        _deep_update(cfg, _load_yaml(project_path))

        # Layer 4: environment variables
        _apply_env_vars(cfg)

        # Layer 5: CLI overrides
        if cli_overrides:
            _deep_update(cfg, cli_overrides)

        # Resolve API key (required)
        api_key = os.getenv("ANTHROPIC_API_KEY", "")
        if not api_key:
            raise ValueError(
                "ANTHROPIC_API_KEY not found in environment or .env file"
            )

        notif = cfg.get("notifications", {})
        watch = cfg.get("watch", {})

        return cls(
            api_key=api_key,
            model=str(cfg.get("model", DEFAULTS["model"])),
            max_tokens=int(cfg.get("max_tokens", DEFAULTS["max_tokens"])),
            max_iterations=int(cfg.get("max_iterations", DEFAULTS["max_iterations"])),
            temperature=float(cfg.get("temperature", DEFAULTS["temperature"])),
            profile=str(cfg.get("profile", DEFAULTS["profile"])),
            session_dir=wd / str(cfg.get("session_dir", DEFAULTS["session_dir"])),
            working_directory=wd,
            auto_index=bool(cfg.get("auto_index", DEFAULTS["auto_index"])),
            plan_mode=bool(cfg.get("plan_mode", DEFAULTS["plan_mode"])),
            keybindings=str(cfg.get("keybindings", DEFAULTS["keybindings"])),
            notifications_bell=bool(notif.get("bell", True)),
            notifications_tmux=bool(notif.get("tmux", False)),
            notifications_webhook=str(notif.get("webhook_url", "")),
            watch_poll_interval=float(watch.get("poll_interval", 1.0)),
        )


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _load_yaml(path: Path) -> dict:
    """Load a YAML config file. Returns empty dict on any error."""
    if not path.exists() or not HAS_YAML:
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _deep_update(base: dict, override: dict) -> None:
    """Recursively merge override into base (in place)."""
    for k, v in override.items():
        if k in base and isinstance(base[k], dict) and isinstance(v, dict):
            _deep_update(base[k], v)
        else:
            base[k] = v


def _deep_copy(d: dict) -> dict:
    """Shallow-recursive copy so nested dicts aren't shared."""
    result = {}
    for k, v in d.items():
        result[k] = dict(v) if isinstance(v, dict) else v
    return result


def _apply_env_vars(cfg: dict) -> None:
    """Apply KUTTY_* environment variable overrides."""
    env_map: dict[str, str] = {
        "KUTTY_MODEL":           "model",
        "KUTTY_PROFILE":         "profile",
        "KUTTY_KEYBINDINGS":     "keybindings",
    }
    int_map: dict[str, str] = {
        "KUTTY_MAX_TOKENS":      "max_tokens",
        "KUTTY_MAX_ITERATIONS":  "max_iterations",
    }
    for env_key, cfg_key in env_map.items():
        val = os.getenv(env_key)
        if val:
            cfg[cfg_key] = val
    for env_key, cfg_key in int_map.items():
        val = os.getenv(env_key)
        if val and val.isdigit():
            cfg[cfg_key] = int(val)
    # Bell / tmux notification flags
    if os.getenv("KUTTY_BELL") in ("0", "false", "False"):
        cfg.setdefault("notifications", {})["bell"] = False
    if os.getenv("KUTTY_TMUX") in ("1", "true", "True"):
        cfg.setdefault("notifications", {})["tmux"] = True
