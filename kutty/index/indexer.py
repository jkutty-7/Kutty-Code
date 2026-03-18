"""Codebase indexer — AST-based symbol extraction for Python, regex for others.

Provides search_codebase and get_symbol_info tools without tree-sitter.
Index stored in .kutty/index.json for fast reuse.
"""

import ast
import json
import os
import re
from pathlib import Path
from typing import Any

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build", ".mypy_cache"}
MAX_FILE_SIZE = 500_000  # 500KB


def _extract_python_symbols(file_path: Path) -> list[dict]:
    """Extract functions, classes, and methods from a Python file using ast."""
    try:
        source = file_path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(source, filename=str(file_path))
    except Exception:
        return []

    symbols = []
    lines = source.splitlines()

    def get_docstring(node) -> str:
        if (isinstance(node.body, list) and node.body and
                isinstance(node.body[0], ast.Expr) and
                isinstance(node.body[0].value, ast.Constant) and
                isinstance(node.body[0].value.value, str)):
            return node.body[0].value.value.split("\n")[0][:120]
        return ""

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.append({
                "name": node.name,
                "type": "function" if isinstance(node, ast.FunctionDef) else "async_function",
                "line": node.lineno,
                "file": str(file_path),
                "docstring": get_docstring(node),
            })
        elif isinstance(node, ast.ClassDef):
            symbols.append({
                "name": node.name,
                "type": "class",
                "line": node.lineno,
                "file": str(file_path),
                "docstring": get_docstring(node),
            })

    return symbols


def _extract_generic_symbols(file_path: Path) -> list[dict]:
    """Basic symbol extraction for non-Python files using regex."""
    try:
        source = file_path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return []

    symbols = []
    patterns = [
        (r"^(?:export\s+)?(?:async\s+)?function\s+(\w+)", "function"),
        (r"^(?:export\s+)?class\s+(\w+)", "class"),
        (r"^(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s+)?\(", "arrow_function"),
        (r"^def\s+(\w+)", "function"),
    ]
    for i, line in enumerate(source.splitlines(), 1):
        for pattern, sym_type in patterns:
            m = re.match(pattern, line.strip())
            if m:
                symbols.append({
                    "name": m.group(1),
                    "type": sym_type,
                    "line": i,
                    "file": str(file_path),
                    "docstring": "",
                })
    return symbols


def build_index(root: Path) -> dict[str, Any]:
    """Walk the project and build a symbol index."""
    index: dict[str, list[dict]] = {}

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for fname in filenames:
            fpath = Path(dirpath) / fname
            if fpath.stat().st_size > MAX_FILE_SIZE:
                continue
            ext = fpath.suffix.lower()
            if ext == ".py":
                syms = _extract_python_symbols(fpath)
            elif ext in {".js", ".ts", ".jsx", ".tsx", ".mjs"}:
                syms = _extract_generic_symbols(fpath)
            else:
                continue
            if syms:
                index[str(fpath)] = syms

    return index


def save_index(index: dict, root: Path) -> Path:
    kutty_dir = root / ".kutty"
    kutty_dir.mkdir(exist_ok=True)
    idx_path = kutty_dir / "index.json"
    idx_path.write_text(json.dumps(index, indent=2), encoding="utf-8")
    return idx_path


def load_index(root: Path) -> dict | None:
    idx_path = root / ".kutty" / "index.json"
    if idx_path.exists():
        try:
            return json.loads(idx_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return None


def search_symbols(index: dict, query: str, symbol_type: str = None) -> list[dict]:
    """Search the index by symbol name (case-insensitive substring match)."""
    query_lower = query.lower()
    results = []
    for file_path, symbols in index.items():
        for sym in symbols:
            if query_lower in sym["name"].lower():
                if symbol_type and sym["type"] != symbol_type:
                    continue
                results.append(sym)
    # Sort: exact name match first, then by name length
    results.sort(key=lambda s: (s["name"].lower() != query_lower, len(s["name"])))
    return results[:50]
