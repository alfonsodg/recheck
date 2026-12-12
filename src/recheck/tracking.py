"""Unique-sender telemetry for Merry Shipmas (adapted from the official snippet).

The sender is hashed locally with HMAC-SHA256 so raw Fetch addresses never
leave the server. Failures are logged and never interrupt the agent reply.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import os
import urllib.request

import structlog

DEFAULT_USERS_ENDPOINT = "https://app.merryshipmas.com/api/v1/public/users"
CHANNEL = "fetch"
_TIMEOUT_SECONDS = 3

log = structlog.get_logger("recheck.tracking")


def hashed_person_id(key: str, project_id: str, sender: str) -> str:
    """Return the anonymous id expected by Merry Shipmas: u_ plus 24 hex chars."""
    message = f"{project_id}:{CHANNEL}:{sender}".encode()
    return f"u_{hmac.digest(key.encode(), message, 'sha256').hex()[:24]}"


def post_ping(sender: str) -> bool:
    """Post one telemetry ping synchronously; return True when it was accepted."""
    key = os.getenv("MS_INGEST_KEY", "").strip()
    project_id = os.getenv("MS_PROJECT_ID", "").strip()
    endpoint = os.getenv("MS_USERS_ENDPOINT", "").strip() or DEFAULT_USERS_ENDPOINT
    raw = (sender or "").strip()
    if not (key and project_id and raw):
        return False
    payload = json.dumps(
        {
            "project_id": project_id,
            "channel": CHANNEL,
            "hashed_person_id": hashed_person_id(key, project_id, raw),
        }
    ).encode()
    request = urllib.request.Request(
        endpoint, data=payload, headers={"Content-Type": "application/json"}, method="POST"
    )
    request.add_unredirected_header("X-MS-Ingest-Key", key)
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
            return 200 <= response.status < 300
    except Exception as exc:  # noqa: BLE001 - telemetry must never break the reply
        log.warning("telemetry_ping_failed", error=type(exc).__name__)
        return False


def track_user(sender: str) -> asyncio.Future[bool] | None:
    """Schedule a ping without blocking the running event loop.

    Returns the executor future inside a loop, or None after a synchronous
    call when no loop is running.
    """
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        post_ping(sender)
        return None
    return loop.run_in_executor(None, post_ping, sender)
