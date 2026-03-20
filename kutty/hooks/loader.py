"""Parse .kutty/hooks.yaml into hook definitions."""

from pathlib import Path

try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False


def load_hooks(working_dir: Path) -> dict[str, list[dict]]:
    """Load hook definitions from .kutty/hooks.yaml.

    Returns:
        Dict mapping event names to list of hook dicts.
        Each hook: {"command": "...", "match": "*.py"}

    Supported events:
        after_file_write  — fires after write_file or edit_file
        after_edit        — alias for after_file_write
        before_commit     — fires before git_commit
        after_tool        — fires after any tool execution
    """
    if not HAS_YAML:
        return {}

    hooks_path = working_dir / ".kutty" / "hooks.yaml"
    if not hooks_path.exists():
        return {}

    try:
        with open(hooks_path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        hooks_raw = data.get("hooks", {})
        result: dict[str, list[dict]] = {}

        for event, hooks in hooks_raw.items():
            if isinstance(hooks, list):
                result[event] = []
                for h in hooks:
                    if isinstance(h, str):
                        result[event].append({"command": h})
                    elif isinstance(h, dict):
                        result[event].append(h)
            elif isinstance(hooks, str):
                result[event] = [{"command": hooks}]

        return result
    except Exception:
        return {}
