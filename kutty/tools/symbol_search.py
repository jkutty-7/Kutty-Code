"""search_codebase and get_symbol_info tools using the AST-based indexer."""

from pathlib import Path
from .registry import BaseTool, PermissionLevel
from ..index.indexer import build_index, load_index, save_index, search_symbols


def _get_or_build_index(root: Path) -> dict:
    idx = load_index(root)
    if idx is None:
        idx = build_index(root)
        save_index(idx, root)
    return idx


class SearchCodebaseTool(BaseTool):

    @property
    def name(self) -> str:
        return "search_codebase"

    @property
    def description(self) -> str:
        return (
            "Search the codebase for symbols (functions, classes, methods) by name. "
            "Faster than grep for finding definitions. "
            "Builds an AST index on first use (cached in .kutty/index.json). "
            "Use get_symbol_info to get details about a specific symbol."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Symbol name to search for (partial match supported)",
                },
                "symbol_type": {
                    "type": "string",
                    "enum": ["function", "class", "async_function"],
                    "description": "Filter by symbol type (optional)",
                },
                "path": {
                    "type": "string",
                    "description": "Project root to search. Default: current directory",
                },
            },
            "required": ["query"],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.SAFE

    def execute(self, query: str, symbol_type: str = None, path: str = ".") -> str:
        root = Path(path)
        index = _get_or_build_index(root)
        results = search_symbols(index, query, symbol_type)

        if not results:
            return f"No symbols found matching '{query}'"

        lines = [f"Found {len(results)} symbol(s) matching '{query}':\n"]
        for sym in results:
            doc = f"  # {sym['docstring']}" if sym["docstring"] else ""
            lines.append(f"  {sym['type']:16} {sym['name']:<30} {sym['file']}:{sym['line']}{doc}")

        return "\n".join(lines)


class GetSymbolInfoTool(BaseTool):

    @property
    def name(self) -> str:
        return "get_symbol_info"

    @property
    def description(self) -> str:
        return (
            "Get detailed information about a specific symbol: its definition location, "
            "docstring, and the lines of source code around it. "
            "Use after search_codebase to get the full definition."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "symbol_name": {
                    "type": "string",
                    "description": "Exact name of the symbol to look up",
                },
                "file_path": {
                    "type": "string",
                    "description": "Narrow search to a specific file (optional)",
                },
                "path": {
                    "type": "string",
                    "description": "Project root. Default: current directory",
                },
            },
            "required": ["symbol_name"],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.SAFE

    def execute(self, symbol_name: str, file_path: str = None, path: str = ".") -> str:
        root = Path(path)
        index = _get_or_build_index(root)
        results = search_symbols(index, symbol_name)

        # Filter to exact name matches
        exact = [s for s in results if s["name"] == symbol_name]
        if file_path:
            exact = [s for s in exact if file_path in s["file"]]

        if not exact:
            return f"Symbol '{symbol_name}' not found in index. Try search_codebase first."

        output_parts = []
        for sym in exact[:3]:  # show up to 3 matches
            fpath = Path(sym["file"])
            line_no = sym["line"]

            header = f"{'='*60}\n{sym['type'].upper()}: {sym['name']}\nFile: {sym['file']}:{line_no}"
            if sym["docstring"]:
                header += f"\nDoc: {sym['docstring']}"

            # Read the source lines around the definition
            try:
                lines = fpath.read_text(encoding="utf-8").splitlines()
                start = max(0, line_no - 1)
                # Show up to 40 lines of the definition
                snippet_lines = []
                for i, l in enumerate(lines[start:start + 40], start=line_no):
                    snippet_lines.append(f"{i:>5}  {l}")
                snippet = "\n".join(snippet_lines)
            except Exception:
                snippet = "(could not read source)"

            output_parts.append(f"{header}\n\n{snippet}")

        return "\n\n".join(output_parts)
