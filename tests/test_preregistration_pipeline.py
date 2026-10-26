from models import Block, Document, Result
from pipeline import apply_preregistration_detection


def _document(text):
    return Document(
        blocks=[Block("heading", "Method"), Block("paragraph", text)],
        format="pdf",
        raw_characters=len(text),
    )


def test_pipeline_populates_cambridge_preregistration_evidence():
    result = Result(doi="10.1017/jdm.2024.40")
    document = _document(
        "The sample size and experimental design were preregistered, and the "
        "preregistration details can be accessed at "
        "https://aspredicted.org/r272a.pdf."
    )

    apply_preregistration_detection(result, document)

    assert result.preregistration_detected is True
    assert result.preregistration_platform == "ASPREDICTED"
    assert "https://aspredicted.org/r272a.pdf" in result.preregistration_links
    assert "were preregistered" in result.preregistration_text
    assert result.preregistration_method


def test_pipeline_records_explicit_negative_after_running():
    result = Result(doi="10.0000/negative")
    document = _document("Data and code are available at https://osf.io/7pbuz.")

    apply_preregistration_detection(result, document)

    assert result.preregistration_detected is False
    assert result.preregistration_text == ""
    assert result.preregistration_links == ""
    assert result.preregistration_platform == ""
    assert result.preregistration_method == ""


def test_pipeline_leaves_not_evaluated_as_none_without_document():
    result = Result(doi="10.0000/unavailable")
    assert result.preregistration_detected is None

    apply_preregistration_detection(result, None)

    assert result.preregistration_detected is None
