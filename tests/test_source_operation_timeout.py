"""Tests for hard source-operation timeout result shape and validation."""
import pytest

from source_operation import retrieve_source_bounded


def candidate():
    return {
        "url": "https://example.invalid/article",
        "source": "openalex_oa",
        "format": "html",
        "headers": {},
    }


def test_rejects_invalid_deadline():
    with pytest.raises(ValueError):
        retrieve_source_bounded(candidate(), timeout=0)


def test_timeout_returns_normal_failed_analysis(monkeypatch):
    # A tiny deadline exercises the parent timeout/termination path. The child
    # may not finish Windows/POSIX spawn before this expires, which is exactly
    # the behavior under test.
    result = retrieve_source_bounded(candidate(), timeout=1)
    assert result["document"] is None
    assert result["source"] == "openalex_oa"
    assert result["failure_class"] in {
        "SOURCE_OPERATION_TIMEOUT",
        "SOURCE_OPERATION_FAILED",
        "CONNECTION_FAILED",
        "HTTP_RETRIEVAL_ERROR",
    }
