"""Dependency graph tool for Kutty Code v2.

Analyses import/require statements to show how files relate to each other.
Works for Python (ast-based) and JS/TS (regex-based).

Tool: get_dependency_graph
"""

import ast
import re
from pathlib import Path

from ..registry import BaseTool, PermissionLevel

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build"}


# ---------------------------------------------------------------------------
# Extraction helpers
# ---------------------------------------------------------------------------

def _python_imports(file_path: Path) -> list[str]:
    """Extract imported module names from a Python file using ast."""
    try:
        source = file_path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(source, filename=str(file_path))
    except Exception:
        return []

    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                # Relative imports: resolve relative to file
                if node.level and node.level > 0:
                    imports.append(f"(relative) {node.module or ''}")
                else:
                    imports.append(node.module.split(".")[0])
    return list(dict.fromkeys(imports))  # deduplicate, preserve order


def _js_imports(file_path: Path) -> list[str]:
    """Extract imported module paths from a JS/TS file using regex."""
    try:
        source = file_path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return []

    patterns = [
        r'import\s+.*?\s+from\s+[\'"]([^\'"]+)[\'"]',
        r'require\s*\(\s*[\'"]([^\'"]+)[\'"]\s*\)',
        r'import\s*\(\s*[\'"]([^\'"]+)[\'"]\s*\)',
    ]
    imports = []
    for pat in patterns:
        for m in re.finditer(pat, source):
            imports.append(m.group(1))
    return list(dict.fromkeys(imports))


def build_dependency_graph(
    file_path: Path,
    project_root: Path,
    depth: int = 1,
) -> dict[str, list[str]]:
    """Build an import dependency graph starting from file_path.

    Args:
        file_path: Starting file to analyse.
        project_root: Root of the project (to resolve relative imports).
        depth: How many levels of dependencies to follow.

    Returns:
        Dict mapping file path strings to lists of imported module/file strings.
    """
    graph: dict[str, list[str]] = {}
    visited: set[Path] = set()
    queue: list[tuple[Path, int]] = [(file_path, 0)]

    while queue:
        current, level = queue.pop(0)
        if current in visited or level > depth:
            continue
        visited.add(current)

        ext = current.suffix.lower()
        if ext == ".py":
            deps = _python_imports(current)
        elif ext in {".js", ".ts", ".jsx", ".tsx", ".mjs"}:
            deps = _js_imports(current)
        else:
            continue

        graph[str(current)] = deps

        # Attempt to resolve relative/local imports to actual files
        if level < depth:
            for dep in deps:
                if dep.startswith(".") or dep.startswith("(relative)"):
                    # Try resolving relative to current file's directory
                    dep_clean = dep.replace("(relative) ", "").lstrip(".")
                    for ext2 in (".py", ".ts", ".js", ".tsx", ".jsx"):
                        candidate = current.parent / (dep_clean.replace(".", "/") + ext2)
                        if candidate.exists() and candidate not in visited:
                            queue.append((candidate, level + 1))

    return graph


# ---------------------------------------------------------------------------
# Tool definition
# ---------------------------------------------------------------------------

class GetDependencyGraphTool(BaseTool):

    @property
    def name(self) -> str:
        return "get_dependency_graph"

    @property
    def description(self) -> str:
        return (
            "Show import/require dependency relationships for a file or module. "
            "Reveals what a file depends on and (optionally) what depends on it. "
            "Useful before refactoring to understand impact."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Path to the file to analyse (absolute or relative to cwd)",
                },
                "depth": {
                    "type": "integer",
                    "description": "How many dependency levels to follow (default 1, max 3)",
                    "default": 1,
                },
                "show_reverse": {
                    "type": "boolean",
                    "description": "Also show which project files import this file (reverse deps)",
                    "default": False,
                },
            },
            "required": ["file_path"],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.SAFE

    def execute(
        self,
        file_path: str,
        depth: int = 1,
        show_reverse: bool = False,
    ) -> str:
        target = Path(file_path).resolve()
        if not target.exists():
            return f"File not found: {file_path}"

        depth = max(1, min(depth, 3))
        project_root = target.parent

        # Walk up to find likely project root (has .git or pyproject.toml)
        for ancestor in target.parents:
            if (ancestor / ".git").exists() or (ancestor / "pyproject.toml").exists():
                project_root = ancestor
                break

        graph = build_dependency_graph(target, project_root, depth)

        lines = [f"Dependency graph for: {target.name}"]
        lines.append("=" * 50)

        for file, deps in graph.items():
            short = Path(file).name
            lines.append(f"\n{short}")
            if deps:
                for d in deps[:30]:
                    lines.append(f"  -> {d}")
            else:
                lines.append("  (no imports found)")

        if show_reverse:
            lines.append("\n" + "=" * 50)
            lines.append(f"Files that import {target.name}:")
            reverse = _find_reverse_deps(target, project_root)
            if reverse:
                for r in reverse[:20]:
                    lines.append(f"  <- {r}")
            else:
                lines.append("  (none found in project)")

        return "\n".join(lines)


def _find_reverse_deps(target: Path, project_root: Path) -> list[str]:
    """Find project files that import the target file (by module name)."""
    module_name = target.stem
    results = []

    for dirpath, dirnames, filenames in __import__("os").walk(project_root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fname in filenames:
            fpath = Path(dirpath) / fname
            if fpath == target:
                continue
            ext = fpath.suffix.lower()
            if ext == ".py":
                imports = _python_imports(fpath)
            elif ext in {".js", ".ts", ".jsx", ".tsx"}:
                imports = _js_imports(fpath)
            else:
                continue
            if any(module_name in imp for imp in imports):
                try:
                    results.append(str(fpath.relative_to(project_root)))
                except ValueError:
                    results.append(str(fpath))

    return results
