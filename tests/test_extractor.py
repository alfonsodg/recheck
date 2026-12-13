"""Tests for the Nebius claim extractor (issue #6).

Real-endpoint tests need NEBIUS_API_KEY and NEBIUS_MODEL_ID and run on the
validation node; they are skipped elsewhere.
"""

from __future__ import annotations

import os

import pytest

from recheck import extractor

needs_nebius = pytest.mark.skipif(
    not (os.getenv("NEBIUS_API_KEY") and os.getenv("NEBIUS_MODEL_ID")),
    reason="Nebius credentials not set",
)


def test_parse_claim_accepts_valid_json() -> None:
    """A well-formed model answer becomes a validated Claim."""
    claim = extractor.parse_claim(
        '{"indicator": "inflation", "country": "per", "year": 2022, "comparator": "gt", "value": 8}'
    )
    assert claim is not None
    assert claim.country == "PER" and claim.comparator == "gt" and claim.value == 8


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        '{"indicator": null, "country": "PER", "year": 2022, "comparator": "gt", "value": 8}',
        '{"indicator": "crime", "country": "PER", "year": 2022, "comparator": "gt", "value": 8}',
        (
            '{"indicator": "inflation", "country": "PER", "year": 2022, "comparator": "about", '
            '"value": 8}'
        ),
        '{"indicator": "inflation", "country": "PER", "year": 2022, "comparator": "gt"}',
    ],
)
def test_parse_claim_rejects_unusable_answers(raw: str) -> None:
    """Anything outside the catalogue or schema yields None (cannot verify)."""
    assert extractor.parse_claim(raw) is None


def test_settings_require_model_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """The model id is never a literal: it must come from NEBIUS_MODEL_ID."""
    monkeypatch.delenv("NEBIUS_MODEL_ID", raising=False)
    with pytest.raises(extractor.ExtractorConfigError, match="NEBIUS_MODEL_ID"):
        extractor.Settings.from_env()


def test_prompt_lists_every_indicator() -> None:
    """The system prompt offers exactly the catalogue keys."""
    from recheck.verdict import INDICATORS

    prompt = extractor.system_prompt()
    assert all(key in prompt for key in INDICATORS)


@needs_nebius
async def test_real_extraction_with_telemetry() -> None:
    """The live open model extracts the Peru claim and reports model and latency."""
    extraction = await extractor.extract("Inflation in Peru was above 8% in 2022")
    assert extraction.claim is not None
    assert extraction.claim.indicator == "inflation"
    assert extraction.claim.country == "PER"
    assert extraction.claim.year == 2022
    assert extraction.claim.comparator in {"gt", "gte"}
    assert extraction.claim.value == 8
    assert extraction.model == os.environ["NEBIUS_MODEL_ID"]
    assert extraction.latency_ms > 0 and extraction.completion_tokens > 0


@needs_nebius
async def test_real_extraction_scales_population() -> None:
    """Population in billions is converted to people."""
    extraction = await extractor.extract("The world population passed 8 billion in 2022")
    assert extraction.claim is not None
    assert extraction.claim.country == "WLD"
    assert extraction.claim.value == pytest.approx(8e9)
