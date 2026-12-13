"""Tests for the claim-to-verdict pipeline (issue #9)."""

from __future__ import annotations

import os
import time

import pytest

from recheck import describe, pipeline
from recheck.extractor import Claim, Extraction
from recheck.sandbox import SandboxRun

live = pytest.mark.skipif(
    not (
        os.getenv("NEBIUS_API_KEY") and os.getenv("NEBIUS_MODEL_ID") and os.getenv("LUXOR_API_KEY")
    ),
    reason="Nebius and Luxor credentials not set",
)

CLAIM = Claim(indicator="inflation", country="PER", year=2022, comparator="gt", value=8)
EXTRACTION = Extraction(claim=CLAIM, model="open/model", latency_ms=900, completion_tokens=45)
RUN = SandboxRun(
    session_id="sess-1",
    exit_code=0,
    duration_ms=1100,
    stdout="",
    stderr="",
    result={
        "verdict": "TRUE",
        "actual": 8.3337,
        "year": 2022,
        "gap": 0.0417,
        "indicator": "Inflation, consumer prices",
        "unit": "%",
        "source": "https://api.worldbank.org/v2/country/PER/indicator/FP.CPI.TOTL.ZG?format=json&date=2022",
    },
)


def test_render_verdict_has_value_source_and_proofs() -> None:
    """The answer shows verdict, real figure, source and both runtime proofs."""
    text = pipeline.render(CLAIM, EXTRACTION, RUN)
    assert "TRUE" in text
    assert "8.33 %" in text and "2022" in text
    assert RUN.result["source"] in text
    assert "Nebius Token Factory | open/model | 900 ms | 50.0 tok/s" in text
    assert "Luxor sandbox sess-1 | exit 0 | 1100 ms" in text


def test_render_cannot_verify_never_shows_a_number() -> None:
    """Without data the answer says so and gives no figure."""
    run = SandboxRun("sess-2", 0, 800, "", "", {"verdict": "CANNOT_VERIFY", "reason": "no data"})
    text = pipeline.render(CLAIM, EXTRACTION, run)
    assert "CANNOT VERIFY" in text and "no data" in text
    assert "8.33" not in text


def test_format_number_scales_large_values() -> None:
    """Large counts are shown in billions or millions."""
    assert describe.format_number(7988550201, "people") == "7.99 billion people"
    assert describe.format_number(126_000_000, "people") == "126.00 million people"
    assert describe.format_number(3.638, "%") == "3.64 %"


async def test_unparseable_claim_is_cannot_verify() -> None:
    """When the model finds no catalogue claim, the sandbox is not used."""
    extraction = Extraction(claim=None, model="open/model", latency_ms=700, completion_tokens=10)

    async def fake_extract(_text: str) -> Extraction:
        """Return a fixed extraction without network access."""
        return extraction

    result = await pipeline.check("hello", extract=fake_extract)
    assert "CANNOT VERIFY" in result.summary
    assert "Nebius Token Factory | open/model" in result.summary


@live
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Inflation in Peru was above 8% in 2022", "TRUE"),
        ("The world population passed 8 billion in 2022", "MISLEADING"),
        ("US unemployment was under 4% in 2023", "TRUE"),
        ("Argentina's inflation was below 100% in 2023", "FALSE"),
        ("Mexico's GDP grew 3.1% in 2023", "TRUE"),
        ("US GDP more than doubled between 2000 and 2023", "TRUE"),
        ("Peru had higher inflation than Chile in 2022", "FALSE"),
        ("India was the most populous country in 2023", "TRUE"),
        ("Argentina had the highest inflation in the world in 2023", "MISLEADING"),
    ],
)
async def test_live_end_to_end_under_deadline(text: str, expected: str) -> None:
    """Real Nebius plus real Luxor give the expected verdict well under 15 s."""
    started = time.perf_counter()
    result = await pipeline.check(text)
    elapsed = time.perf_counter() - started
    assert f"**{expected}**" in result.summary
    assert "api.worldbank.org" in result.summary
    assert elapsed < 15


def test_render_formats_the_claimed_value_with_its_unit() -> None:
    """Large claimed values are written like the real figure, never in e-notation."""
    claim = Claim(indicator="population", country="WLD", year=2022, comparator="gt", value=8e9)
    run = SandboxRun(
        "s",
        0,
        1,
        "",
        "",
        {
            **RUN.result,
            "verdict": "MISLEADING",
            "actual": 7988550201,
            "unit": "people",
            "indicator": "Population",
        },
    )
    text = pipeline.render(claim, EXTRACTION, run)
    assert "above 8.00 billion people" in text
    assert "e+09" not in text


def test_proof_lines_are_separate_paragraphs() -> None:
    """ASI:One joins single newlines, so each proof line is its own paragraph."""
    text = pipeline.render(CLAIM, EXTRACTION, RUN)
    assert "`\n\n`Luxor sandbox" in text


def test_world_aggregate_is_named() -> None:
    """The WLD aggregate is shown as 'the world'."""
    claim = Claim(indicator="population", country="WLD", year=2022, comparator="gt", value=8e9)
    run = SandboxRun("s", 0, 1, "", "", {**RUN.result, "unit": "people", "indicator": "Population"})
    assert "Population in the world, 2022" in pipeline.render(claim, EXTRACTION, run)


@live
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("US CO2 emissions per person were above 10 tonnes in 2022", "TRUE"),
        ("China emitted more CO2 than any other country in 2022", "TRUE"),
        ("More than half of Peru's electricity came from renewables in 2023", "TRUE"),
    ],
)
async def test_live_owid_claims(text: str, expected: str) -> None:
    """Claims on Our World in Data indicators run end to end under 15 s."""
    started = time.perf_counter()
    result = await pipeline.check(text)
    assert time.perf_counter() - started < 15
    assert f"**{expected}**" in result.summary
    assert "ourworldindata.org" in result.summary
