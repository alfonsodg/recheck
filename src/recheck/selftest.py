"""Health check and end-to-end self-test of the running agent (issue #16).

Run with ``recheck-selftest``. It probes the agent port and the three
dependencies, replays the example claims through the real pipeline, appends one
JSON line to SELFTEST_LOG and exits 1 when anything failed.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import structlog

from recheck import pipeline

log = structlog.get_logger("recheck.selftest")

EXAMPLES = (
    ("Inflation in Peru was above 8% in 2022", "TRUE"),
    ("The world population passed 8 billion in 2022", "MISLEADING"),
    ("US unemployment was under 4% in 2023", "TRUE"),
    ("Argentina's inflation was below 100% in 2023", "FALSE"),
    ("US GDP more than doubled between 2000 and 2023", "TRUE"),
)
WORLD_BANK_PROBE = (
    "https://api.worldbank.org/v2/country/WLD/indicator/SP.POP.TOTL?format=json&date=2022"
)


def _http_ok(url: str, headers: dict[str, str] | None = None, timeout: float = 8) -> bool:
    """True when the URL answers 200 within the timeout."""
    request = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status == 200
    except OSError:
        return False


def probe_dependencies() -> dict[str, bool]:
    """Reachability of the agent port, Nebius and the World Bank."""
    port = int(os.getenv("AGENT_PORT", "8001"))
    with socket.socket() as sock:
        sock.settimeout(2)
        agent_up = sock.connect_ex(("127.0.0.1", port)) == 0
    base = os.getenv("NEBIUS_BASE_URL", "").rstrip("/")
    key = os.getenv("NEBIUS_API_KEY", "")
    return {
        "agent_port": agent_up,
        "nebius": bool(base) and _http_ok(f"{base}/models", {"Authorization": f"Bearer {key}"}),
        "world_bank": _http_ok(WORLD_BANK_PROBE),
    }


async def run_example(text: str, expected: str) -> dict[str, object]:
    """Run one claim through the pipeline and record verdict match and timing."""
    started = time.perf_counter()
    try:
        result = await pipeline.check(text)
        ok = f"**{expected}**" in result.summary
        error = ""
    except Exception as exc:  # noqa: BLE001 - a failed check is a recorded finding
        ok, error = False, type(exc).__name__
    ms = int((time.perf_counter() - started) * 1000)
    return {"claim": text, "expected": expected, "ok": ok, "ms": ms, "error": error}


async def run_selftest() -> dict[str, object]:
    """Probe dependencies, replay the examples and build the report."""
    deps = probe_dependencies()
    examples = [await run_example(text, expected) for text, expected in EXAMPLES]
    sla_ms = int(float(os.getenv("AGENT_SLA_SECONDS", "15")) * 1000)
    slow = [e["claim"] for e in examples if int(str(e["ms"])) > sla_ms]
    ok = all(deps.values()) and all(e["ok"] for e in examples) and not slow
    return {
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "ok": ok,
        "dependencies": deps,
        "examples": examples,
        "slower_than_sla": slow,
    }


def main() -> None:
    """CLI entry point: print the report, append it to SELFTEST_LOG, exit 1 on failure."""
    report = asyncio.run(run_selftest())
    line = json.dumps(report, ensure_ascii=False)
    print(line)
    path = Path(os.getenv("SELFTEST_LOG", "selftest.jsonl"))
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")
    raise SystemExit(0 if report["ok"] else 1)
