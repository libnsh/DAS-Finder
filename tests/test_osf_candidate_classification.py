"""Regression tests for OpenAlex OSF candidate classification."""
from retrieval import authoritative_negative, openalex, repo


def test_osf_urls_are_repository_locations():
    assert repo("https://osf.io/bys2c") is True
    assert repo("http://osf.io/bys2c/") is True


def test_openalex_osf_location_is_not_publisher_oa():
    work = {
        "id": "https://openalex.org/WTEST",
        "content_urls": {},
        "has_content": {},
        "best_oa_location": {
            "landing_page_url": "https://osf.io/bys2c",
        },
        "primary_location": None,
        "locations": [],
    }

    candidates = openalex(work)
    candidate = next(x for x in candidates if x["url"] == "https://osf.io/bys2c")

    assert candidate["source"] == "openalex_repository"
    assert candidate["authority"] == "repository_copy"
    assert candidate["repository"] is True
    assert candidate["priority"] == 60


def test_osf_location_cannot_establish_authoritative_negative():
    candidate = {
        "url": "https://osf.io/bys2c",
        "source": "openalex_repository",
        "format": "html",
        "priority": 60,
        "authority": "repository_copy",
        "repository": True,
    }
    analysis = {
        "article_like": True,
        "fulltext_complete": True,
    }

    assert authoritative_negative(candidate, analysis) is False
