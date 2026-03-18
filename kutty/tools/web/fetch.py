"""fetch_url tool — fetch and extract readable content from a URL."""

import urllib.request
import urllib.error
import html
import re
from ..registry import BaseTool, PermissionLevel

MAX_CONTENT = 20_000
USER_AGENT = "Mozilla/5.0 (compatible; KuttyCode/2.0; +https://github.com/kuttycode)"


def _strip_html(raw: str) -> str:
    """Minimal HTML → readable text conversion without external deps."""
    # Remove script and style blocks
    raw = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.DOTALL | re.IGNORECASE)
    # Replace block elements with newlines
    raw = re.sub(r"<(br|p|div|h[1-6]|li|tr|blockquote)[^>]*>", "\n", raw, flags=re.IGNORECASE)
    # Remove all remaining tags
    raw = re.sub(r"<[^>]+>", "", raw)
    # Decode HTML entities
    raw = html.unescape(raw)
    # Collapse whitespace
    raw = re.sub(r"[ \t]+", " ", raw)
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    return raw.strip()


class FetchUrlTool(BaseTool):

    @property
    def name(self) -> str:
        return "fetch_url"

    @property
    def description(self) -> str:
        return (
            "Fetch readable content from a URL. "
            "Strips HTML tags and returns clean text. "
            "Use for reading documentation, GitHub pages, error references, or any web page."
        )

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The URL to fetch",
                },
                "max_chars": {
                    "type": "integer",
                    "description": f"Maximum characters to return. Default: {MAX_CONTENT}",
                },
            },
            "required": ["url"],
        }

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.SAFE

    def execute(self, url: str, max_chars: int = MAX_CONTENT) -> str:
        if not url.startswith(("http://", "https://")):
            return "Error: URL must start with http:// or https://"

        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                content_type = resp.headers.get("Content-Type", "")
                raw = resp.read(500_000).decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            return f"HTTP Error {e.code}: {e.reason} — {url}"
        except urllib.error.URLError as e:
            return f"URL Error: {e.reason} — {url}"
        except Exception as e:
            return f"Error fetching {url}: {e}"

        # Convert HTML to text
        if "html" in content_type or raw.lstrip().startswith("<"):
            text = _strip_html(raw)
        else:
            text = raw

        if len(text) > max_chars:
            text = text[:max_chars] + f"\n\n... (content truncated at {max_chars} chars)"

        return f"URL: {url}\n\n{text}"
