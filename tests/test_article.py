"""Tests for article checks (issue #13)."""

from __future__ import annotations

import os
import time

import pytest

from recheck import article, pipeline
from recheck.extractor import ArticleExtraction, Claim
from recheck.sandbox import SandboxRun

live = pytest.mark.skipif(
    not (
        os.getenv("NEBIUS_API_KEY") and os.getenv("NEBIUS_MODEL_ID") and os.getenv("LUXOR_API_KEY")
    ),
    reason="Nebius and Luxor credentials not set",
)

CLAIM = Claim(indicator="inflation", country="PER", year=2022, comparator="eq", value=8.3)
EXTRACTION = ArticleExtraction(
    items=[("Inflation in Peru reached 8.3% in 2022.", CLAIM)],
    model="open/model",
    latency_ms=2000,
    completion_tokens=100,
)
CHECKS = SandboxRun(
    "sess-check",
    0,
    1500,
    "",
    "",
    {
        "results": [
            {
                "verdict": "TRUE",
                "actual": 8.33,
                "year": 2022,
                "indicator": "Inflation, consumer prices",
                "unit": "%",
                "kind": "value",
                "source": "https://api.worldbank.org/v2/country/PER/indicator/FP.CPI.TOTL.ZG?format=json&date=2022",
            }
        ]
    },
)


def test_render_lists_each_claim_with_quote_and_proofs() -> None:
    """The report quotes the article, explains each verdict and shows every VM."""
    fetched = SandboxRun("sess-page", 0, 900, "", "", {"ok": True})
    text = article.render("Peru news", EXTRACTION, CHECKS, fetched)
    assert "### Article check: Peru news" in text
    assert "1 claims checked: 1 TRUE." in text
    assert "> Inflation in Peru reached 8.3% in 2022." in text
    assert "Luxor sandbox (page) sess-page" in text
    assert "Luxor sandbox (recompute) sess-check" in text
    assert "Nebius Token Factory | open/model | 2000 ms | 50.0 tok/s" in text


def test_render_without_fetch_has_no_page_line() -> None:
    """Pasted text needs no page VM."""
    assert "(page)" not in article.render("your text", EXTRACTION, CHECKS, None)


PASTED = (
    "Peru's economy faced pressure last year. Inflation in Peru reached 8.3% in 2022, the "
    "highest level in decades, while neighbouring Chile saw prices rise 11.6%. Meanwhile "
    "India overtook China as the most populous country in 2023. Analysts expect growth to "
    "recover next year."
)


@live
async def test_live_pasted_article() -> None:
    """A pasted paragraph is routed to the article flow and checked under 15 s."""
    started = time.perf_counter()
    result = await pipeline.check(PASTED)
    assert time.perf_counter() - started < 15
    assert "### Article check: your text" in result.summary
    assert "TRUE" in result.summary
    assert "(recompute)" in result.summary and "(page)" not in result.summary


@live
async def test_live_article_link(full_network: None) -> None:
    """A real link is fetched in a VM and its claims are checked under 15 s."""
    started = time.perf_counter()
    result = await pipeline.check("check https://en.wikipedia.org/wiki/Economy_of_Peru")
    assert time.perf_counter() - started < 15
    assert "Article check: Economy of Peru" in result.summary
    assert "(page)" in result.summary


@live
async def test_live_blocked_link_asks_for_text(full_network: None) -> None:
    """A site that refuses bots gets an honest answer, not a guess."""
    result = await pipeline.check(
        "https://www.imf.org/en/News/Articles/2023/11/15/pr23397-argentina"
    )
    assert "could not open that page" in result.summary


async def test_links_under_restricted_network_ask_for_text(monkeypatch: pytest.MonkeyPatch) -> None:
    """When the VM cannot browse, a link gets an honest 'paste the text' answer."""
    from recheck import sandbox

    async def restricted(_url: str) -> None:
        """Simulate a workspace without purchased credits."""
        raise sandbox.NetworkRestricted("credits")

    monkeypatch.setattr(sandbox, "fetch_page", restricted)
    result = await article.check_article("see https://example.org/a", "https://example.org/a")
    assert "cannot open links right now" in result.summary
