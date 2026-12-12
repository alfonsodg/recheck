"""Structural smoke test: the package is importable."""

import recheck


def test_package_has_docstring() -> None:
    """The package exposes a non-empty docstring."""
    assert recheck.__doc__
