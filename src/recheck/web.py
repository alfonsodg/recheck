"""Public guest demo: paste a claim and see the same answer the agent gives.

Runs on a loopback port behind Nginx. No login and no secrets in the page; each
client has a small rate limit and claims are length-bounded.
"""

from __future__ import annotations

import asyncio
import html
import os
import re
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path

import structlog
from aiohttp import web

from recheck import handler, pipeline
from recheck.handler import Worker

log = structlog.get_logger("recheck.web")

_PAGE = Path(__file__).with_name("demo.html")
_URL = re.compile(r"https?://[^\s<>\"']+")


@dataclass(frozen=True)
class Settings:
    """Demo server limits, read from DEMO_* variables."""

    host: str = "127.0.0.1"
    port: int = 8460
    max_chars: int = 2000
    rate_limit: int = 10
    rate_window: float = 600.0

    @classmethod
    def from_env(cls) -> Settings:
        """Build settings from the environment, keeping defaults when unset."""
        return cls(
            host=os.getenv("DEMO_HOST", "127.0.0.1"),
            port=int(os.getenv("DEMO_PORT", "8460")),
            max_chars=int(os.getenv("DEMO_MAX_CHARS", "2000")),
            rate_limit=int(os.getenv("DEMO_RATE_LIMIT", "10")),
            rate_window=float(os.getenv("DEMO_RATE_WINDOW_SECONDS", "600")),
        )


def _inline(text: str) -> str:
    """Escape one line, then apply bold, code and links."""
    out = html.escape(text, quote=False)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    return _URL.sub(lambda m: _link(html.unescape(m.group(0))), out)


def _link(url: str) -> str:
    """An escaped external link that opens in a new tab."""
    safe = html.escape(url, quote=True)
    return f'<a href="{safe}" target="_blank" rel="noopener noreferrer">{safe}</a>'


def render_markdown(text: str) -> str:
    """Small, safe Markdown subset used by the agent answers."""
    blocks: list[str] = []
    for line in text.splitlines():
        if line.startswith("### "):
            blocks.append(f"<h3>{_inline(line[4:])}</h3>")
        elif line.startswith("> "):
            blocks.append(f"<blockquote>{_inline(line[2:])}</blockquote>")
        elif line.strip():
            blocks.append(f"<p>{_inline(line)}</p>")
    return "\n".join(blocks)


class RateLimiter:
    """Sliding-window limit of requests per client key."""

    def __init__(self, limit: int, window: float) -> None:
        """Keep up to `limit` timestamps per key inside `window` seconds."""
        self.limit, self.window = limit, window
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        """Record a hit and say whether it is within the limit."""
        now, hits = time.monotonic(), self._hits[key]
        while hits and now - hits[0] > self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            return False
        hits.append(now)
        return True


def _client_key(request: web.Request) -> str:
    """Client address; Nginx on loopback passes the real one in X-Real-IP."""
    if request.remote in ("127.0.0.1", "::1"):
        return request.headers.get("X-Real-IP", request.remote or "local")
    return request.remote or "unknown"


def create_app(worker: Worker | None = None, settings: Settings | None = None) -> web.Application:
    """Build the demo application around the same worker the agent uses."""
    cfg = settings or Settings.from_env()
    limiter = RateLimiter(cfg.rate_limit, cfg.rate_window)
    run = worker or pipeline.check
    page = _PAGE.read_text(encoding="utf-8")

    async def index(_request: web.Request) -> web.Response:
        """The static page with the form."""
        return web.Response(text=page, content_type="text/html")

    async def health(_request: web.Request) -> web.Response:
        """Liveness probe for Nginx and the self-test."""
        return web.json_response({"ok": True})

    async def check(request: web.Request) -> web.Response:
        """Validate, rate-limit and answer one claim."""
        try:
            text = (await request.json()).get("text")
        except ValueError, AttributeError:
            text = None
        if not isinstance(text, str) or not text.strip() or len(text) > cfg.max_chars:
            return web.json_response(
                {"error": f"Send 1 to {cfg.max_chars} characters."}, status=400
            )
        if not limiter.allow(_client_key(request)):
            return web.json_response({"error": "Too many checks, try again later."}, status=429)
        answer = await handler.handle_query(text, worker=run)
        log.info("demo_check", chars=len(text))
        return web.json_response({"html": render_markdown(answer)})

    app = web.Application(client_max_size=64 * 1024)
    app.add_routes([web.get("/", index), web.get("/health", health), web.post("/check", check)])
    return app


async def _serve(settings: Settings) -> None:
    """Run the app on the configured loopback address until cancelled."""
    runner = web.AppRunner(create_app(settings=settings))
    await runner.setup()
    await web.TCPSite(runner, settings.host, settings.port).start()
    log.info("demo_listening", host=settings.host, port=settings.port)
    await asyncio.Event().wait()


def main() -> None:
    """Entry point: recheck-demo."""
    asyncio.run(_serve(Settings.from_env()))
