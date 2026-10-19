"""Regression tests for deterministic publisher-specific DAS patterns."""
from detection import detect, heading_match, nature_online_content_pointer
from models import Block, Document


def doc(*blocks):
    return Document(list(blocks), "test", sum(len(b.text) for b in blocks))


def main():
    # Lancet-family structured heading should be recognised deterministically.
    assert heading_match("Data sharing") == "data sharing"
    lancet = detect(
        doc(
            Block("heading", "Results"),
            Block("paragraph", "All available periods with CGM data were included."),
            Block("heading", "Data sharing"),
            Block(
                "paragraph",
                "The data that support the findings of this study are "
                "available from the corresponding author upon reasonable request.",
            ),
            Block("heading", "Declaration of interests"),
        )
    )
    assert lancet.status == "FULL_STATEMENT_FOUND"
    assert lancet.heading == "data sharing"
    assert "corresponding author" in lancet.text

    # A free-text discussion of data sharing must not become a heading match.
    assert heading_match("Greater data sharing is needed across the field") is None

    # A broad Data sharing heading without an access proposition is rejected.
    generic = detect(
        doc(
            Block("heading", "Data sharing"),
            Block("paragraph", "Greater data sharing would improve future research."),
            Block("heading", "References"),
        )
    )
    assert generic.status == "NO_STATEMENT_FOUND"
    assert "proposition not validated" in generic.rejected_candidates

    nature_text = (
        "Online content Any methods, additional references, Nature Portfolio "
        "reporting summaries, source data, extended data, supplementary "
        "information, acknowledgements, peer review information; details of "
        "author contributions and competing interests; and statements of data "
        "and code availability are available at "
        "https://doi.org/10.1038/s41591-025-03953-8."
    )
    assert nature_online_content_pointer(nature_text)
    nature = detect(doc(Block("paragraph", nature_text)))
    assert nature.status == "NO_STATEMENT_FOUND"
    assert "Nature Online content pointer" in nature.rejected_candidates

    print("Deterministic publisher-pattern regressions: PASS")


if __name__ == "__main__":
    main()
