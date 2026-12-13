"""Tests for readable-text extraction from HTML (issue #13).

The parser is stdlib-only because it runs inside the Luxor VM.
"""

from __future__ import annotations

from recheck import page

HTML = """<html><head><title>Inflation news</title><style>p{color:red}</style>
<script>var x = "Inflation was 99% in 2022";</script></head>
<body><nav>Home | World</nav><article><h1>Peru inflation</h1>
<p>Inflation in Peru was above 8% in 2022, the statistics office said.</p>
<p>Unemployment   fell.</p></article><footer>Cookies</footer></body></html>"""


def test_extracts_title_and_paragraphs() -> None:
    """Title and article paragraphs are kept, whitespace normalised."""
    result = page.extract(HTML)
    assert result["title"] == "Inflation news"
    assert "Inflation in Peru was above 8% in 2022" in result["text"]
    assert "Unemployment fell." in result["text"]


def test_drops_scripts_styles_and_chrome() -> None:
    """Script, style, nav and footer content never reach the model."""
    text = page.extract(HTML)["text"]
    assert "99%" not in text and "color:red" not in text
    assert "Home | World" not in text and "Cookies" not in text


def test_text_is_bounded() -> None:
    """Long pages are cut to the configured number of characters."""
    long_html = "<p>" + "word " * 10000 + "</p>"
    assert len(page.extract(long_html, max_chars=500)["text"]) <= 500


def test_find_url() -> None:
    """The first http(s) link in a message is the article to check."""
    assert page.find_url("check this https://example.org/a?b=1 please") == (
        "https://example.org/a?b=1"
    )
    assert page.find_url("no link here") is None


def test_looks_like_article() -> None:
    """Links, long texts and texts with several numeric sentences are articles."""
    assert page.looks_like_article("see https://example.org/x", min_chars=280)
    assert page.looks_like_article("word " * 80, min_chars=280)
    two = "Inflation hit 8.3% in 2022. Chile saw 11.6%. Growth may recover."
    assert page.looks_like_article(two, min_chars=280)
    assert not page.looks_like_article("Inflation in Peru was above 8% in 2022", min_chars=280)
