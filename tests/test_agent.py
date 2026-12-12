"""Tests for agent configuration (issue #4)."""

from __future__ import annotations

import asyncio

import pytest

from recheck import agent


@pytest.mark.parametrize("seed", ["", "  ", "replace-with-a-random-seed-phrase"])
def test_placeholder_seed_is_rejected(monkeypatch: pytest.MonkeyPatch, seed: str) -> None:
    """The agent refuses to start without a real, stable seed."""
    monkeypatch.setenv("AGENT_SEED", seed)
    with pytest.raises(ValueError, match="AGENT_SEED"):
        agent.load_seed()


def test_seed_is_read_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """A real seed is returned unchanged."""
    monkeypatch.setenv("AGENT_SEED", "a" * 48)
    assert agent.load_seed() == "a" * 48


def test_address_is_deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    """The same seed always yields the same agent1q address."""
    monkeypatch.setenv("AGENT_SEED", "b" * 48)
    monkeypatch.setenv("AGENT_MAILBOX", "false")
    loop = asyncio.new_event_loop()
    try:
        first = agent.create_agent(loop).address
        second = agent.create_agent(loop).address
    finally:
        loop.close()
    assert first == second and first.startswith("agent1q")
