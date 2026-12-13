"""Claim to verdict: Nebius extraction, Luxor recomputation, rendered answer."""

from __future__ import annotations

import os
import time
from collections.abc import Awaitable, Callable

import structlog

from recheck import extractor, sandbox
from recheck.extractor import Claim, Extraction
from recheck.handler import AGENT_TITLE, SpecialistResult
from recheck.sandbox import SandboxRun

log = structlog.get_logger("recheck.pipeline")

Extract = Callable[[str], Awaitable[Extraction]]

_LABELS = {
    "TRUE": "✅ **TRUE**",
    "FALSE": "❌ **FALSE**",
    "MISLEADING": "⚠️ **MISLEADING**",
    "CANNOT_VERIFY": "❔ **CANNOT VERIFY**",
}
_WORDS = {"eq": "was", "gt": "above", "gte": "at least", "lt": "below", "lte": "at most"}
_COVERAGE = (
    "I can check inflation, GDP growth, unemployment, population, GDP, GDP per capita, "
    "life expectancy and extreme poverty for any country, from World Bank open data."
)


def format_number(value: float, unit: str) -> str:
    """Human-readable figure with its unit."""
    for size, word in ((1e12, "trillion"), (1e9, "billion"), (1e6, "million")):
        if abs(value) >= size:
            return f"{value / size:.2f} {word} {unit}"
    return f"{value:.2f} {unit}"


def _place(country: str) -> str:
    """Readable place name for World Bank aggregates; ISO codes stay as they are."""
    return "the world" if country == "WLD" else country


def nebius_line(extraction: Extraction) -> str:
    """Runtime proof of the open model, read from the live response."""
    return (
        f"Nebius Token Factory | {extraction.model} | {extraction.latency_ms} ms | "
        f"{extraction.tokens_per_sec} tok/s"
    )


def render(claim: Claim, extraction: Extraction, run: SandboxRun) -> str:
    """Markdown answer: verdict, real figure, source and runtime proofs."""
    result = run.result
    label = str(result.get("verdict", "CANNOT_VERIFY"))
    unit = str(result.get("unit", ""))
    claimed = f"{_WORDS[claim.comparator]} {format_number(claim.value, unit)}"
    lines = [f"{_LABELS.get(label, _LABELS['CANNOT_VERIFY'])}", ""]
    if label == "CANNOT_VERIFY":
        lines.append(f"I could not check this claim: {result.get('reason', 'no data')}.")
    else:
        figure = format_number(float(result["actual"]), unit)
        lines.append(
            f"Claim: {result['indicator']} in {_place(claim.country)}, {claim.year or 'latest'}, "
            f"{claimed}. World Bank value for {result['year']}: **{figure}**."
        )
    if result.get("source"):
        lines += ["", f"Source: {result['source']}"]
    lines += [
        "",
        f"`{nebius_line(extraction)}`",
        "",
        f"`Luxor sandbox {run.session_id} | exit {run.exit_code} | {run.duration_ms} ms`",
    ]
    code_url = os.getenv("RECHECK_CODE_URL", "").strip()
    if code_url:
        lines += ["", f"Code run in the sandbox: {code_url}"]
    return "\n".join(lines)


async def check(text: str, *, extract: Extract | None = None) -> SpecialistResult:
    """Run the full check for one message and return the answer to show."""
    started = time.perf_counter()
    extraction = await (extract or extractor.extract)(text)
    if extraction.claim is None:
        summary = "\n".join(
            [
                _LABELS["CANNOT_VERIFY"],
                "",
                "I did not find a claim I can check.",
                _COVERAGE,
                "",
                f"`{nebius_line(extraction)}`",
            ]
        )
    else:
        run = await sandbox.run_claim(extraction.claim.model_dump())
        summary = render(extraction.claim, extraction, run)
    total = int((time.perf_counter() - started) * 1000)
    log.info("check_done", ms=total, model=extraction.model)
    return SpecialistResult(
        title=AGENT_TITLE, summary=summary, model=extraction.model, latency_ms=total
    )
