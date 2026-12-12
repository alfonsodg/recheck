"""Tests for the Merry Shipmas unique-sender telemetry (issue #3)."""

from __future__ import annotations

import hashlib
import hmac
import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import ClassVar

import pytest

from recheck import tracking

KEY = "test-ingest-key"
PROJECT = "recheck-test"
SENDER = "agent1qsender"


class _Recorder(BaseHTTPRequestHandler):
    """HTTP handler that stores each request for later inspection."""

    received: ClassVar[list[dict[str, object]]] = []

    def do_POST(self) -> None:
        """Record headers and JSON body, then answer 200."""
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length))
        _Recorder.received.append({"ingest_key": self.headers.get("X-MS-Ingest-Key"), "body": body})
        self.send_response(200)
        self.end_headers()

    def log_message(self, *_args: object) -> None:
        """Silence the default stderr logging."""


@pytest.fixture
def server() -> Iterator[str]:
    """Start a local HTTP server and yield its users endpoint URL."""
    _Recorder.received = []
    httpd = HTTPServer(("127.0.0.1", 0), _Recorder)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}/api/v1/public/users"
    httpd.shutdown()


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, server: str) -> str:
    """Configure telemetry environment variables pointing at the local server."""
    monkeypatch.setenv("MS_INGEST_KEY", KEY)
    monkeypatch.setenv("MS_PROJECT_ID", PROJECT)
    monkeypatch.setenv("MS_USERS_ENDPOINT", server)
    return server


def test_hashed_person_id_matches_spec() -> None:
    """The id is u_ plus the first 24 hex chars of HMAC-SHA256(project:fetch:sender)."""
    expected = hmac.new(KEY.encode(), f"{PROJECT}:fetch:{SENDER}".encode(), hashlib.sha256)
    assert tracking.hashed_person_id(KEY, PROJECT, SENDER) == f"u_{expected.hexdigest()[:24]}"


def test_post_sends_payload_and_header(env: str) -> None:
    """A ping posts project_id, channel and hashed id with the ingest header."""
    assert tracking.post_ping(SENDER) is True
    (request,) = _Recorder.received
    body = request["body"]
    assert body == {
        "project_id": PROJECT,
        "channel": "fetch",
        "hashed_person_id": tracking.hashed_person_id(KEY, PROJECT, SENDER),
    }
    assert request["ingest_key"] == KEY
    assert SENDER not in json.dumps(body)


@pytest.mark.parametrize("missing", ["MS_INGEST_KEY", "MS_PROJECT_ID"])
def test_missing_config_sends_nothing(
    env: str, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    """Without key or project id no request is made."""
    monkeypatch.delenv(missing)
    assert tracking.post_ping(SENDER) is False
    assert _Recorder.received == []


def test_empty_sender_sends_nothing(env: str) -> None:
    """An empty sender is ignored."""
    assert tracking.post_ping("  ") is False
    assert _Recorder.received == []


def test_network_error_does_not_raise(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An unreachable endpoint returns False, logs a warning and never leaks the key."""
    monkeypatch.setenv("MS_INGEST_KEY", KEY)
    monkeypatch.setenv("MS_PROJECT_ID", PROJECT)
    monkeypatch.setenv("MS_USERS_ENDPOINT", "http://127.0.0.1:9/unreachable")
    assert tracking.post_ping(SENDER) is False
    out = capsys.readouterr()
    assert "telemetry_ping_failed" in out.out + out.err
    assert KEY not in out.out + out.err
    assert SENDER not in out.out + out.err


async def test_track_user_is_non_blocking(env: str) -> None:
    """Inside an event loop the ping runs in an executor and is awaitable."""
    future = tracking.track_user(SENDER)
    assert future is not None
    assert await future is True
