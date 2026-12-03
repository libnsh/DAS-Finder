import pytest
from jsonschema import ValidationError
from applicability_classifier import classify_publication, unclassified_record, validate_classification

@pytest.mark.parametrize("payload, subtype, applicability", [
    ({"publication_type_raw":"Editorial"}, "NON_RESEARCH_OUTPUT", "NOT_NORMALLY_EXPECTED"),
    ({"publication_type_raw":"Systematic review"}, "EVIDENCE_SYNTHESIS", "EXPECTED"),
    ({"publication_type_raw":"Article", "abstract":"We conducted 28 semi-structured interviews and thematic analysis."}, "EMPIRICAL_QUALITATIVE", "EXPECTED"),
    ({"publication_type_raw":"Article", "abstract":"This randomized controlled trial recruited participants. Statistical analysis was undertaken."}, "EMPIRICAL_QUANTITATIVE", "EXPECTED"),
    ({"publication_type_raw":"Article", "abstract":"A mixed-methods study using interviews and a questionnaire survey."}, "MIXED_METHODS", "EXPECTED"),
    ({"publication_type_raw":"Article", "abstract":"We performed numerical modelling and simulations."}, "COMPUTATIONAL_MODELLING", "EXPECTED"),
    ({"publication_type_raw":"Article", "abstract":"We undertook secondary data analysis using administrative data."}, "SECONDARY_DATA_RESEARCH", "EXPECTED"),
    ({"publication_type_raw":"Review article", "abstract":"This narrative review develops a conceptual framework."}, "CONCEPTUAL_NON_EMPIRICAL", "NOT_NORMALLY_EXPECTED"),
])
def test_expected_classifications(payload, subtype, applicability):
    got = classify_publication(payload)
    assert got["research_subtype"] == subtype
    assert got["das_applicability"] == applicability
    validate_classification(got)

def test_sparse_article_is_unclear_and_reviewable():
    got = classify_publication({"publication_type_raw":"Article", "title":"Changing places"})
    assert got["research_subtype"] == "UNCLEAR"
    assert got["applicability_confidence"] == "LOW"
    assert got["classification_review_required"] is True

def test_das_fields_do_not_change_classification():
    base = {"publication_type_raw":"Article", "abstract":"We conducted semi-structured interviews and thematic analysis."}
    a = classify_publication(base)
    b = classify_publication({**base, "das_status":"NO_STATEMENT_FOUND", "das_evidence":"No data are available."})
    assert a == b

def test_unclassified_state_valid():
    got = unclassified_record("Article")
    assert got["research_subtype"] is None
    assert got["classification_review_required"] is None

def test_schema_rejects_partial_null_state():
    got = unclassified_record("Article")
    got["das_applicability"] = "EXPECTED"
    with pytest.raises(ValidationError):
        validate_classification(got)

def test_schema_rejects_low_without_review():
    got = classify_publication({"publication_type_raw":"Article", "title":"Changing places"})
    got["classification_review_required"] = False
    with pytest.raises(ValidationError):
        validate_classification(got)

def test_schema_rejects_text_rule_without_evidence():
    got = classify_publication({"publication_type_raw":"Article", "abstract":"We conducted semi-structured interviews."})
    got["applicability_evidence"] = None
    with pytest.raises(ValidationError):
        validate_classification(got)
