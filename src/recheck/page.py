"""Fetch a web page and keep its readable text (stdlib only, runs in the VM).

This module is copied into the Luxor VM, so untrusted pages are downloaded and
parsed only inside the sandbox, never on the agent host.
"""

from __future__ import annotations

import re
import urllib.request
from html.parser import HTMLParser

USER_AGENT = "Mozilla/5.0 (compatible; RecheckBot/1.0; +https://asi1.ai/ai/recheck-ai)"
FETCH_TIMEOUT_SECONDS = 6
MAX_BYTES = 2_000_000
DEFAULT_MAX_CHARS = 6000
_SKIP = {"script", "style", "noscript", "nav", "footer", "header", "aside", "form", "svg"}
_BLOCKS = {"p", "h1", "h2", "h3", "li", "blockquote", "td", "figcaption"}
_URL = re.compile(r"https?://[^\s<>\"']+")


def find_url(text: str) -> str | None:
    """Return the first http(s) URL in the text, if any."""
    match = _URL.search(text or "")
    return match.group(0).rstrip(".,);]") if match else None


def looks_like_article(text: str, min_chars: int) -> bool:
    """A link, a long text or two or more sentences with figures are an article."""
    if find_url(text) or len(text) >= min_chars:
        return True
    sentences = [part for part in re.split(r"(?<=[.!?])\s+", text) if re.search(r"\d", part)]
    return len(sentences) >= 2


class _Reader(HTMLParser):
    """Collect the title and the text of content blocks, skipping page chrome."""

    def __init__(self) -> None:
        """Start with empty buffers."""
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.blocks: list[str] = []
        self._skip = 0
        self._in_title = False
        self._current: list[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        """Track skipped regions, the title and the start of a block."""
        if tag in _SKIP:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag in _BLOCKS:
            self._flush()

    def handle_endtag(self, tag: str) -> None:
        """Close skipped regions, the title and blocks."""
        if tag in _SKIP and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False
        elif tag in _BLOCKS:
            self._flush()

    def handle_data(self, data: str) -> None:
        """Keep text that is outside skipped regions."""
        if self._in_title:
            self.title += data
        elif not self._skip:
            self._current.append(data)

    def _flush(self) -> None:
        """Store the current block as one normalised line."""
        line = " ".join(" ".join(self._current).split())
        if len(line) > 1:
            self.blocks.append(line)
        self._current = []


def extract(html: str, max_chars: int = DEFAULT_MAX_CHARS) -> dict:
    """Title and readable text of an HTML document, bounded to max_chars."""
    reader = _Reader()
    reader.feed(html)
    reader.close()
    reader._flush()
    text = "\n".join(reader.blocks)[:max_chars]
    return {"title": " ".join(reader.title.split()), "text": text}


def fetch(url: str, max_chars: int = DEFAULT_MAX_CHARS) -> dict:
    """Download a page and return its title, text and final URL."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT_SECONDS) as response:
        raw = response.read(MAX_BYTES)
        charset = response.headers.get_content_charset() or "utf-8"
        final_url = response.geturl()
    return {**extract(raw.decode(charset, errors="replace"), max_chars), "url": final_url}


def main(params: dict) -> dict:
    """Fetch the page in params['url']; errors become a JSON result, never a crash."""
    try:
        return {"ok": True, **fetch(str(params["url"]), int(params.get("max_chars", 6000)))}
    except Exception as exc:  # noqa: BLE001 - the agent reports any fetch failure
        return {"ok": False, "reason": type(exc).__name__, "url": params.get("url")}
