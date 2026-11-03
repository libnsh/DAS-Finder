"""Regression tests for publisher VOR completeness and authoritative negatives.

Motivating case: DOI 10.1177/20416695251317148. The SAGE DOI route can
return a short access/article shell containing headings and navigation but not
the substantive article. Such a representation must not support an
authoritative NO_STATEMENT_FOUND result.
"""

from pathlib import Path

import fulltext
from retrieval import authoritative_negative


SAGE_ACCESS_SHELL = """
<html><body>
<h1>Monocular blur impairs heading judgements from optic flow</h1>
<h2>Abstract</h2>
<h2>Methods</h2>
<h2>Results</h2>
<h2>Discussion</h2>
<h2>Declaration of Conflicting Interests</h2>
<h2>Funding</h2>
<h2>ORCID iDs</h2>
<h2>Data availability statement</h2>
<h2>References</h2>
<h2>Supplementary Material</h2>
<h2>Article versions</h2>
<h2>Authors</h2>
<h2>Affiliations</h2>
<h2>Metrics</h2>
<h2>Figures &amp; Media</h2>
<h2>Tables</h2>
<h2>View options</h2>
<h2>PDF/EPUB</h2>
<h2>Access options</h2>
<p>Click the button below for the full-text content</p>
<p>Alternatively, view purchase options below.</p>
<p>Sign in</p>
<p>Access personal subscriptions, purchases, paired institutional or society access.</p>
</body></html>
"""


def test_incomplete_publisher_vor_cannot_support_authoritative_negative():
    candidate = {
        "url": "https://doi.org/10.1177/20416695251317148",
        "source": "doi_publisher",
        "format": "html",
        "authority": "publisher_vor",
        "repository": False,
    }
    analysis = {"article_like": True, "fulltext_complete": False}
    assert authoritative_negative(candidate, analysis) is False


def test_complete_publisher_vor_may_support_authoritative_negative():
    candidate = {
        "url": "https://example.test/article",
        "source": "doi_publisher",
        "format": "html",
        "authority": "publisher_vor",
        "repository": False,
    }
    analysis = {"article_like": True, "fulltext_complete": True}
    assert authoritative_negative(candidate, analysis) is True


def test_repository_copy_not_authoritative_from_completeness_alone():
    candidate = {
        "url": "https://eprints.whiterose.ac.uk/example/article.pdf",
        "source": "openalex_repository",
        "format": "pdf",
        "authority": "repository_copy",
        "repository": True,
    }
    analysis = {"article_like": True, "fulltext_complete": True}
    assert authoritative_negative(candidate, analysis) is False


def test_sage_shell_fixture_documents_regression_markers():
    low = SAGE_ACCESS_SHELL.lower()
    assert "data availability statement" in low
    assert "click the button below for the full-text content" in low
    assert "access options" in low
    assert "sign in" in low
    assert "data and analysis code" not in low
    assert "data are available" not in low


def test_retrieve_source_marks_sage_access_shell_incomplete(monkeypatch, tmp_path):
    """Red regression test: parsed SAGE access shell must not be complete.

    This isolates retrieve_source() completeness assignment from HTML parsing.
    The parser is stubbed to reproduce the real SAGE outcome: a successfully
    parsed, article-shaped shell with 3,021 extracted characters. Current
    retrieve_source() should therefore reach its completeness assignment and
    FAIL only because it sets fulltext_complete=True unconditionally.
    """
    from types import SimpleNamespace

    payload = SAGE_ACCESS_SHELL.encode("utf-8")

    class FakeResponse:
        content = payload
        url = "https://journals.sagepub.com/doi/10.1177/20416695251317148"

    def fake_get(*args, **kwargs):
        return FakeResponse()

    # Reproduce the material facts observed from the real SAGE representation.
    fake_document = SimpleNamespace(
        raw_characters=3021,
        blocks=[
            SimpleNamespace(
                kind="heading",
                text="Data availability statement",
            ),
            SimpleNamespace(
                kind="paragraph",
                text=(
                    "Click the button below for the full-text content. "
                    "Access options. Loading institutional access options. "
                    "Alternatively, view purchase options below. "
                    "Sign in. Access personal subscriptions, purchases, "
                    "paired institutional or society access."
                ),
            ),
        ],
        format="html",
    )

    cache_target = tmp_path / "sage-shell.html"
    monkeypatch.setattr(fulltext, "content_path", lambda url, fmt: cache_target)
    monkeypatch.setattr(fulltext.CLIENT, "get", fake_get)
    monkeypatch.setattr(fulltext, "html_document", lambda data: fake_document)
    monkeypatch.setattr(
        fulltext,
        "supplement_evidence",
        lambda data, fmt, base_url="": (False, [], []),
    )

    candidate = {
        "url": "https://doi.org/10.1177/20416695251317148",
        "source": "doi_publisher",
        "format": "html",
        "priority": 20,
        "authority": "publisher_vor",
        "repository": False,
        "headers": {},
    }

    result = fulltext.retrieve_source(candidate, "")

    # These assertions ensure the test reaches the real bug rather than failing
    # because the synthetic fixture could not be parsed.
    assert result["document"] is fake_document
    assert result["document"].raw_characters == 3021
    assert result["article_like"] is True

    # RED assertion against current fulltext.py.
    assert result["fulltext_complete"] is False
    assert authoritative_negative(candidate, result) is False
