"""Check every numeric claim of a news link or a pasted text.

The page is downloaded and parsed inside a Luxor VM scoped to its host; the
claims are then recomputed together in a second VM scoped to the data host.
"""

from __future__ import annotations

import time
from collections import Counter

import structlog

from recheck import extractor, sandbox
from recheck.describe import LABELS, explain, label
from recheck.extractor import ArticleExtraction, Claim
from recheck.handler import AGENT_TITLE, SpecialistResult
from recheck.i18n import tr
from recheck.sandbox import SandboxRun

log = structlog.get_logger("recheck.article")


def luxor_line(run: SandboxRun, purpose: str) -> str:
    """Runtime proof of one Luxor VM."""
    return f"`{sandbox.luxor_proof(run, purpose)}`"


def nebius_line(extraction: ArticleExtraction) -> str:
    """Runtime proof of the open model on the article."""
    return (
        f"`Nebius Token Factory | {extraction.model} | {extraction.latency_ms} ms | "
        f"{extraction.tokens_per_sec} tok/s`"
    )


def _claim_block(index: int, quote: str, claim: Claim, result: dict) -> list[str]:
    """Lines for one checked claim: verdict, quote, explanation and source."""
    verdict, lang = str(result.get("verdict", "CANNOT_VERIFY")), claim.language
    lines = [f"**{index}.** {label(verdict, lang)}", f"> {quote}"]
    if verdict == "CANNOT_VERIFY":
        lines.append(f"{tr('Not checked', lang)}: {result.get('reason', 'no data')}.")
    else:
        lines.append(explain(claim, result))
    if result.get("source"):
        lines.append(f"{tr('Source', lang)}: {result['source']}")
    return lines + [""]


def render(
    title: str, extraction: ArticleExtraction, checks: SandboxRun, fetched: SandboxRun | None
) -> str:
    """Markdown report for an article: summary, one block per claim, proofs."""
    results = checks.result.get("results", [])
    counts = Counter(str(r.get("verdict", "CANNOT_VERIFY")) for r in results)
    lang = extraction.items[0][1].language if extraction.items else "en"
    summary = ", ".join(f"{n} {name.replace('_', ' ')}" for name, n in counts.items())
    lines = [
        f"### {tr('Article check', lang)}: {title}",
        "",
        f"{len(results)} {tr('claims checked', lang)}: {summary}.",
        "",
    ]
    for index, ((quote, claim), result) in enumerate(
        zip(extraction.items, results, strict=True), 1
    ):
        lines += _claim_block(index, quote, claim, result)
    lines.append(nebius_line(extraction))
    if fetched is not None:
        lines += ["", luxor_line(fetched, "page")]
    return "\n".join([*lines, "", luxor_line(checks, "recompute")])


def _result(summary: str, model: str, started: float) -> SpecialistResult:
    """Wrap an article answer with the total latency."""
    total = int((time.perf_counter() - started) * 1000)
    return SpecialistResult(title=AGENT_TITLE, summary=summary, model=model, latency_ms=total)


async def check_article(text: str, url: str | None = None) -> SpecialistResult:
    """Fetch (when a URL is given), find the claims and check them all."""
    started = time.perf_counter()
    fetched, title, body = None, "your text", text
    if url:
        try:
            fetched = await sandbox.fetch_page(url)
        except sandbox.NetworkRestricted:
            summary = (
                f"{LABELS['CANNOT_VERIFY']}\n\nI cannot open links right now. "
                "Paste the article text and I will check it."
            )
            return _result(summary, "none", started)
        if not fetched.result.get("ok"):
            reason = fetched.result.get("reason", "error")
            summary = (
                f"{LABELS['CANNOT_VERIFY']}\n\nI could not open that page ({reason}). "
                "Paste the article text and I will check it.\n\n"
                f"{luxor_line(fetched, 'page')}"
            )
            return _result(summary, "none", started)
        title = fetched.result.get("title") or url
        body = f"{title}\n{fetched.result.get('text', '')}"
    extraction = await extractor.extract_article(body)
    if not extraction.items:
        summary = (
            f"### Article check: {title}\n\nI found no claim I can check against "
            f"open data.\n\n{nebius_line(extraction)}"
        )
        return _result(summary, extraction.model, started)
    checks = await sandbox.run_claims([claim.model_dump() for _, claim in extraction.items])
    log.info("article_checked", claims=len(extraction.items), url=bool(url))
    return _result(render(title, extraction, checks, fetched), extraction.model, started)
