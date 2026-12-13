"""Chat handling: SLA guard, fallbacks and structured replies for ASI:One."""

from __future__ import annotations

import asyncio
import os
import re
import time
from collections.abc import Awaitable, Callable, Sequence

import structlog
from pydantic import BaseModel

log = structlog.get_logger("recheck.handler")

AGENT_TITLE = "Recheck"
_LEADING_MENTIONS = re.compile(r"^(?:@[\w.-]+\s*)+")


class SpecialistResult(BaseModel):
    """Outcome of the specialist task shown to the user."""

    title: str
    summary: str
    model: str = "none"
    latency_ms: int = 0


Worker = Callable[[str], Awaitable[SpecialistResult]]


def sla_seconds_from_env() -> float:
    """Return AGENT_SLA_SECONDS as a positive float (15 when unset or invalid)."""
    try:
        value = float(os.getenv("AGENT_SLA_SECONDS", "15"))
    except ValueError:
        return 15.0
    return value if value > 0 else 15.0


def extract_user_text(items: Sequence[object]) -> str:
    """Join the non-empty text parts of a message, skipping control frames and leading @mentions."""
    parts = [
        text.strip()
        for item in items
        if getattr(item, "type", "") == "text"
        and isinstance(text := getattr(item, "text", None), str)
        and text.strip()
    ]
    return _LEADING_MENTIONS.sub("", "\n".join(parts)).strip()


def format_reply(result: SpecialistResult, status: str) -> str:
    """Render a result as markdown with a proof line (status, model, latency)."""
    return (
        f"### {result.title}\n\n{result.summary.strip()}\n\n"
        f"`{AGENT_TITLE} | status: {status} | model: {result.model} "
        f"| latency: {result.latency_ms} ms`"
    )


async def stub_specialist(text: str) -> SpecialistResult:
    """Day-1 specialist: explain the service until the claim pipeline (#9) lands."""
    return SpecialistResult(
        title=AGENT_TITLE,
        summary=(
            "I check claims with numbers by recomputing them on open data inside an "
            "isolated Linux sandbox, and I return the code and the source as proof. "
            f'I received: "{text[:200]}". Full verification is being rolled out.'
        ),
    )


async def handle_query(
    text: str, *, worker: Worker | None = None, sla_seconds: float | None = None
) -> str:
    """Run the specialist under a hard deadline and always return a clean reply."""
    clean = (text or "").strip()
    if not clean:
        return ""
    deadline = sla_seconds_from_env() if sla_seconds is None else sla_seconds
    started = time.perf_counter()
    try:
        result = await asyncio.wait_for((worker or stub_specialist)(clean), timeout=deadline)
        return format_reply(result, "completed")
    except TimeoutError:
        elapsed = int((time.perf_counter() - started) * 1000)
        log.warning("sla_timeout", elapsed_ms=elapsed, deadline_s=deadline)
        summary = (
            "The check took longer than my reply deadline. Please retry with a narrower claim."
        )
        status = "fallback_timeout"
    except Exception as exc:  # noqa: BLE001 - the user always gets a reply
        elapsed = int((time.perf_counter() - started) * 1000)
        log.error("specialist_failed", elapsed_ms=elapsed, error=type(exc).__name__)
        summary = "I could not complete that check right now. Please try again in a few seconds."
        status = "fallback_error"
    fallback = SpecialistResult(title=AGENT_TITLE, summary=summary, latency_ms=elapsed)
    return format_reply(fallback, status)
