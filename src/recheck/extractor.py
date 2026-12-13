"""Turn free text into a structured claim with an open-weights model on Nebius.

The model id, base URL and key come only from the environment. Every call
reports the live model name, latency and tokens per second, which the reply
shows as runtime proof.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Literal

import structlog
from openai import AsyncOpenAI
from pydantic import BaseModel, ValidationError, field_validator

from recheck.verdict import INDICATORS

log = structlog.get_logger("recheck.extractor")


class ExtractorConfigError(RuntimeError):
    """Required Nebius configuration is missing."""


class Claim(BaseModel):
    """A numeric claim the verdict module can check."""

    indicator: str
    country: str
    year: int | None = None
    comparator: Literal["eq", "gt", "gte", "lt", "lte"]
    value: float

    @field_validator("indicator")
    @classmethod
    def _known_indicator(cls, value: str) -> str:
        """Only catalogue indicators are accepted."""
        if value not in INDICATORS:
            raise ValueError("indicator outside the catalogue")
        return value

    @field_validator("country")
    @classmethod
    def _iso3(cls, value: str) -> str:
        """Country codes are three-letter ISO or World Bank aggregate codes."""
        code = value.strip().upper()
        if len(code) != 3 or not code.isalpha():
            raise ValueError("country must be a 3-letter code")
        return code


@dataclass(frozen=True)
class Settings:
    """Nebius Token Factory connection settings."""

    api_key: str
    base_url: str
    model_id: str
    timeout: float

    @classmethod
    def from_env(cls) -> Settings:
        """Read NEBIUS_* and LLM_TIMEOUT_SECONDS; fail loudly when one is missing."""
        values = {
            name: os.getenv(name, "").strip()
            for name in ("NEBIUS_API_KEY", "NEBIUS_BASE_URL", "NEBIUS_MODEL_ID")
        }
        missing = [name for name, value in values.items() if not value]
        if missing:
            raise ExtractorConfigError(f"missing {', '.join(missing)}")
        return cls(
            api_key=values["NEBIUS_API_KEY"],
            base_url=values["NEBIUS_BASE_URL"],
            model_id=values["NEBIUS_MODEL_ID"],
            timeout=float(os.getenv("LLM_TIMEOUT_SECONDS", "12")),
        )


@dataclass(frozen=True)
class Extraction:
    """Extraction result plus the runtime proof of the open model."""

    claim: Claim | None
    model: str
    latency_ms: int
    completion_tokens: int

    @property
    def tokens_per_sec(self) -> float:
        """Completion throughput measured on this call."""
        return round(self.completion_tokens / max(self.latency_ms / 1000, 1e-3), 1)


def system_prompt() -> str:
    """Instructions listing the catalogue the model must map the claim onto."""
    keys = ", ".join(
        f"{key} ({entry['label']}, {entry['unit']})" for key, entry in INDICATORS.items()
    )
    return (
        "You turn a statistical claim into JSON with keys indicator, country, year, "
        "comparator and value. indicator is one of: " + keys + ", or null if none fits. "
        "country is the ISO 3166-1 alpha-3 code, or WLD for the world. year is an integer "
        "or null. comparator is eq, gt, gte, lt or lte (above/more than = gt, at least = gte, "
        "below/under = lt, about/was = eq). value is a plain number in the unit listed: "
        "percent as a number (8% -> 8), people and US$ in full (8 billion -> 8000000000). "
        "Answer with the JSON object only."
    )


def parse_claim(raw: str) -> Claim | None:
    """Validate the model answer; None means the claim cannot be verified."""
    try:
        return Claim.model_validate_json(raw)
    except ValidationError:
        return None


async def extract(text: str, settings: Settings | None = None) -> Extraction:
    """Ask the open model for the structured claim and measure the call."""
    cfg = settings or Settings.from_env()
    client = AsyncOpenAI(api_key=cfg.api_key, base_url=cfg.base_url, timeout=cfg.timeout)
    started = time.perf_counter()
    response = await client.chat.completions.create(
        model=cfg.model_id,
        temperature=0,
        max_tokens=200,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system_prompt()},
            {"role": "user", "content": text[:1000]},
        ],
    )
    latency = int((time.perf_counter() - started) * 1000)
    raw = response.choices[0].message.content or ""
    tokens = response.usage.completion_tokens if response.usage else 0
    log.info("nebius_extract", model=response.model, latency_ms=latency, tokens=tokens)
    return Extraction(parse_claim(raw), response.model or cfg.model_id, latency, tokens)
