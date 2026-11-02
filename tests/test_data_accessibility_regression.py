"""Regression fixture for Data Accessibility as an explicit DAS heading.

Confirmed false negative: DOI 10.1177/20416695251317148.
The article contains the heading 'Data Accessibility' followed by an
article-specific proposition that data and analysis code are in a repository.
"""

from detection import detect
from models import Block, Document


def test_data_accessibility_heading_is_full_statement():
    document = Document(
        blocks=[
            Block(
                "paragraph",
                "Consent for Publication: The participants were presented with "
                "information regarding publication before agreeing to participate.",
            ),
            Block("heading", "Data Accessibility"),
            Block(
                "paragraph",
                "The data and analysis code can be found in the repository "
                "https://github.com/willsheppard9895/ofAnalysis.",
            ),
            Block(
                "heading",
                "Ethical Considerations",
            ),
            Block(
                "paragraph",
                "The University ethics committee granted ethical approval.",
            ),
        ],
        format="test",
        raw_characters=550,
    )

    result = detect(document)

    assert result.status == "FULL_STATEMENT_FOUND"
    assert result.found is True
    assert result.heading.lower() == "data accessibility"
    assert "data and analysis code" in result.text.lower()
    assert "github.com/willsheppard9895/ofanalysis" in result.text.lower()
