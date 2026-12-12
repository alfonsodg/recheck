"""Tests for the chat handler: SLA guard, fallbacks and reply format (issue #4)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from recheck import handler
from recheck.handler import SpecialistResult


async def _ok(text: str) -> SpecialistResult:
    """Worker that answers at once."""
    return SpecialistResult(title="Recheck", summary=f"seen: {text}", model="m", latency_ms=5)


async def _slow(_text: str) -> SpecialistResult:
    """Worker that never finishes within the guard."""
    await asyncio.sleep(5)
    raise AssertionError("guard did not fire")


async def _broken(_text: str) -> SpecialistResult:
    """Worker that fails."""
    raise RuntimeError("secret detail")


def test_extract_user_text_ignores_control_frames() -> None:
    """Only non-empty text items are joined."""
    items = [
        SimpleNamespace(type="start-session"),
        SimpleNamespace(type="text", text="  CPI rose 40%  "),
        SimpleNamespace(type="text", text=" "),
    ]
    assert handler.extract_user_text(items) == "CPI rose 40%"


async def test_empty_text_returns_empty() -> None:
    """Empty input yields no reply."""
    assert await handler.handle_query("   ", worker=_ok) == ""


async def test_reply_contains_summary_and_proof_line() -> None:
    """A completed answer shows the agent name, the summary and model and latency."""
    reply = await handler.handle_query("claim", worker=_ok, sla_seconds=1)
    assert "Recheck" in reply
    assert "seen: claim" in reply
    assert "model: m" in reply and "latency: 5 ms" in reply
    assert "status: completed" in reply


async def test_timeout_returns_fallback_quickly() -> None:
    """A slow worker is cut by the guard and a fallback is returned."""
    reply = await handler.handle_query("claim", worker=_slow, sla_seconds=0.05)
    assert "status: fallback_timeout" in reply


async def test_error_returns_fallback_without_details() -> None:
    """A failing worker yields a clean fallback that hides the exception text."""
    reply = await handler.handle_query("claim", worker=_broken, sla_seconds=1)
    assert "status: fallback_error" in reply
    assert "secret detail" not in reply


async def test_default_worker_explains_service() -> None:
    """The stub specialist answers with what Recheck does."""
    reply = await handler.handle_query("hello", sla_seconds=1)
    assert "Recheck" in reply and "status: completed" in reply


def test_sla_seconds_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """AGENT_SLA_SECONDS is honoured and invalid values fall back to 15."""
    monkeypatch.setenv("AGENT_SLA_SECONDS", "9")
    assert handler.sla_seconds_from_env() == 9.0
    for bad in ("abc", "-1", "0"):
        monkeypatch.setenv("AGENT_SLA_SECONDS", bad)
        assert handler.sla_seconds_from_env() == 15.0
