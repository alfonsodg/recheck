"""Tests for the public guest demo page (issue #22)."""

from __future__ import annotations

import pytest
from aiohttp.test_utils import TestClient, TestServer

from recheck import web
from recheck.handler import SpecialistResult


async def _answer(text: str) -> SpecialistResult:
    """Worker returning a fixed markdown answer without network access."""
    return SpecialistResult(
        title="Recheck",
        summary=f"✅ **TRUE**\n\nSeen: {text}\n\nSource: https://api.worldbank.org/x?a=1&b=2",
        model="m",
        latency_ms=7,
    )


def _settings(**overrides: object) -> web.Settings:
    """Small limits so the tests can reach them."""
    return web.Settings(**{"max_chars": 50, "rate_limit": 2, "rate_window": 60.0, **overrides})


async def test_index_is_public_html() -> None:
    """The page needs no login and has the form and an example."""
    async with TestClient(TestServer(web.create_app(_answer, _settings()))) as client:
        response = await client.get("/")
        assert response.status == 200
        page = await response.text()
        assert "<form" in page and "Recheck" in page and "Argentina" in page


async def test_check_returns_rendered_answer() -> None:
    """A claim gets the agent answer rendered as safe HTML."""
    async with TestClient(TestServer(web.create_app(_answer, _settings()))) as client:
        response = await client.post("/check", json={"text": "<b>x</b> rose 5%"})
        body = await response.json()
        assert response.status == 200
        assert "<strong>TRUE</strong>" in body["html"]
        assert "&lt;b&gt;x&lt;/b&gt;" in body["html"]
        assert '<a href="https://api.worldbank.org/x?a=1&amp;b=2"' in body["html"]


@pytest.mark.parametrize("payload", [{}, {"text": "   "}, {"text": "x" * 51}, {"text": 5}])
async def test_check_rejects_bad_input(payload: dict) -> None:
    """Empty, too long or non-text claims are refused with 400."""
    async with TestClient(TestServer(web.create_app(_answer, _settings()))) as client:
        response = await client.post("/check", json=payload)
        assert response.status == 400


async def test_rate_limit_per_client() -> None:
    """After the configured number of checks the client gets 429."""
    async with TestClient(TestServer(web.create_app(_answer, _settings()))) as client:
        codes = [
            (await client.post("/check", json={"text": "a 5% claim"})).status for _ in range(3)
        ]
        assert codes == [200, 200, 429]


def test_render_markdown_escapes_and_links() -> None:
    """Markdown subset: bold, code, quotes and links; everything else escaped."""
    html = web.render_markdown("> **A** `b` <i>\nhttps://ex.org/p")
    assert "<blockquote>" in html and "<strong>A</strong>" in html and "<code>b</code>" in html
    assert "&lt;i&gt;" in html and '<a href="https://ex.org/p"' in html


def test_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Port and limits come from DEMO_* variables."""
    monkeypatch.setenv("DEMO_PORT", "8461")
    monkeypatch.setenv("DEMO_RATE_LIMIT", "7")
    settings = web.Settings.from_env()
    assert settings.port == 8461 and settings.rate_limit == 7
