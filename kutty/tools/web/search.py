"""web_search tool — search the web via DuckDuckGo (no API key required)."""

import urllib.request
import urllib.parse
import urllib.error
import json
import re
from ..registry import BaseTool, PermissionLevel

USER_AGENT = "Mozilla/5.0 (compatible; KuttyCode/2.0)"
DDG_API = "https://api.duckduckgo.com/"


def _duckduckgo_search(query: str, max_results: int) -> list[dict]:
    """Use DuckDuckGo instant answer API."""
    params = urllib.parse.urlencode({
        "q": query,
        "format": "json",
        "no_html": "1",
        "skip_disambig": "1",
    })
    url = f"{DDG_API}?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception as e:
        return [{"error": str(e)}]

    results = []

    # Abstract (main answer)
    if data.get("Abstract"):
        results.append({
            "title": data.get("Heading", "Answer"),
            "url": data.get("AbstractURL", ""),
            "snippet": data["Abstract"],
        })

    # Related topics
    for topic in data.get("RelatedTopics", [])[:max_results]:
        if isinstance(topic, dict) and topic.get("Text"):
            results.append({
                "title": topic.get("Text", "")[:80],
                "url": topic.get("FirstURL", ""),
                "snippet": topic.get("Text", ""),
            })
            if len(results) >= max_results:
                break

    return results


class WebSearchTool(BaseTool):

    @property
    def name(self) -> str:
        return "web_search"

    @property
    def description(self) -> str:
        return (
            "Search the web for information. "
            "Returns relevant results with titles, URLs, and snippets. "
            "Use for: documentation lookup, error messages, library APIs, current events."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search query",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum number of results to return. Default: 5",
                },
            },
            "required": ["query"],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.SAFE

    def execute(self, query: str, max_results: int = 5) -> str:
        results = _duckduckgo_search(query, max_results)

        if not results:
            return f"No results found for: {query}"

        if results and "error" in results[0]:
            return f"Search error: {results[0]['error']}"

        lines = [f"Search results for: {query}\n"]
        for i, r in enumerate(results, 1):
            lines.append(f"{i}. {r.get('title', 'No title')}")
            if r.get("url"):
                lines.append(f"   {r['url']}")
            if r.get("snippet"):
                snippet = r["snippet"][:300]
                lines.append(f"   {snippet}")
            lines.append("")

        return "\n".join(lines)
