"""Claim to verdict: Nebius extraction, Luxor recomputation, rendered answer."""

from __future__ import annotations

import os
import time
from collections.abc import Awaitable, Callable

import structlog

from recheck import article, extractor, page, sandbox
from recheck.describe import LABELS as _LABELS
from recheck.describe import explain
from recheck.describe import label as _label
from recheck.extractor import Claim, Extraction
from recheck.handler import AGENT_TITLE, SpecialistResult
from recheck.i18n import tr
from recheck.sandbox import SandboxRun

log = structlog.get_logger("recheck.pipeline")

Extract = Callable[[str], Awaitable[Extraction]]

_COVERAGE = (
    "I can check inflation, GDP, unemployment, population, life expectancy, poverty, "
    "CO2 emissions, renewable electricity, urban population, homicides, child mortality, "
    "internet use and electricity for any country, from World Bank and Our World in Data "
    "open data."
)


def nebius_line(extraction: Extraction) -> str:
    """Runtime proof of the open model, read from the live response."""
    return (
        f"Nebius Token Factory | {extraction.model} | {extraction.latency_ms} ms | "
        f"{extraction.tokens_per_sec} tok/s"
    )


def render(claim: Claim, extraction: Extraction, run: SandboxRun) -> str:
    """Markdown answer: verdict, real figure, source and runtime proofs."""
    result = run.result
    verdict, lang = str(result.get("verdict", "CANNOT_VERIFY")), claim.language
    lines = [_label(verdict, lang), ""]
    if verdict == "CANNOT_VERIFY":
        lines.append(
            f"{tr('I could not check this claim', lang)}: {result.get('reason', 'no data')}."
        )
    else:
        lines.append(explain(claim, result))
    if result.get("source"):
        lines += ["", f"{tr('Source', lang)}: {result['source']}"]
    lines += [
        "",
        f"`{nebius_line(extraction)}`",
        "",
        f"`Luxor sandbox {run.session_id} | exit {run.exit_code} | {run.duration_ms} ms`",
    ]
    code_url = os.getenv("RECHECK_CODE_URL", "").strip()
    if code_url:
        lines += ["", f"{tr('Code run in the sandbox', lang)}: {code_url}"]
    return "\n".join(lines)


async def check(text: str, *, extract: Extract | None = None) -> SpecialistResult:
    """Route a message: a link or a long text is an article, anything else one claim."""
    if page.looks_like_article(text, int(os.getenv("ARTICLE_MIN_CHARS", "280"))):
        return await article.check_article(text, page.find_url(text))
    return await check_claim(text, extract=extract)


async def check_claim(text: str, *, extract: Extract | None = None) -> SpecialistResult:
    """Check one claim and return the answer to show."""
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
