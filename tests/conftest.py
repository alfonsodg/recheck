"""Shared test fixtures."""

from __future__ import annotations

import pytest


@pytest.fixture(scope="session")
def full_network() -> None:
    """Skip a test that needs VM internet access when the Luxor workspace is restricted."""
    import os

    from recheck import sandbox

    if not os.getenv("LUXOR_API_KEY"):
        pytest.skip("LUXOR_API_KEY not set")
    try:
        sandbox._create(sandbox.Settings(), offline=False).close()
    except sandbox.NetworkRestricted:
        pytest.skip("Luxor workspace network is restricted (no purchased credits)")
