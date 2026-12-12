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


def test_handle_and_description_come_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """AGENT_HANDLE and AGENT_DESCRIPTION are passed to the agent registration."""
    monkeypatch.setenv("AGENT_SEED", "c" * 48)
    monkeypatch.setenv("AGENT_MAILBOX", "false")
    monkeypatch.setenv("AGENT_HANDLE", "recheck")
    monkeypatch.setenv("AGENT_DESCRIPTION", "Checks numbers")
    loop = asyncio.new_event_loop()
    try:
        built = agent.create_agent(loop)
    finally:
        loop.close()
    assert built._handle == "recheck"
    assert built._description == "Checks numbers"


def test_handle_is_optional(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without AGENT_HANDLE the agent registers without a handle."""
    monkeypatch.setenv("AGENT_SEED", "d" * 48)
    monkeypatch.setenv("AGENT_MAILBOX", "false")
    monkeypatch.delenv("AGENT_HANDLE", raising=False)
    loop = asyncio.new_event_loop()
    try:
        assert agent.create_agent(loop)._handle is None
    finally:
        loop.close()
