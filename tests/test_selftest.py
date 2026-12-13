"""Tests for the self-test report (issue #16)."""

from __future__ import annotations

import pytest

from recheck import selftest
from recheck.handler import SpecialistResult


@pytest.mark.asyncio
async def test_example_ok_when_verdict_matches(monkeypatch: pytest.MonkeyPatch) -> None:
    """A matching verdict is recorded as ok with its timing."""

    async def fake_check(_text: str) -> SpecialistResult:
        return SpecialistResult(title="t", summary="✅ **TRUE**")

    monkeypatch.setattr(selftest.pipeline, "check", fake_check)
    row = await selftest.run_example("claim", "TRUE")
    assert row["ok"] is True and row["error"] == ""


@pytest.mark.asyncio
async def test_failed_dependency_fails_the_report(monkeypatch: pytest.MonkeyPatch) -> None:
    """A dependency that does not answer makes the whole report not ok."""

    async def fake_check(text: str) -> SpecialistResult:
        verdict = dict(selftest.EXAMPLES)[text]
        return SpecialistResult(title="t", summary=f"**{verdict}**")

    monkeypatch.setattr(selftest.pipeline, "check", fake_check)
    monkeypatch.setattr(
        selftest,
        "probe_dependencies",
        lambda: {"agent_port": True, "nebius": False, "world_bank": True},
    )
    report = await selftest.run_selftest()
    assert report["ok"] is False and all(e["ok"] for e in report["examples"])


@pytest.mark.asyncio
async def test_exception_is_recorded_not_raised(monkeypatch: pytest.MonkeyPatch) -> None:
    """A crashing check is a failed example with the error name."""

    async def boom(_text: str) -> SpecialistResult:
        raise RuntimeError

    monkeypatch.setattr(selftest.pipeline, "check", boom)
    row = await selftest.run_example("claim", "TRUE")
    assert row["ok"] is False and row["error"] == "RuntimeError"
