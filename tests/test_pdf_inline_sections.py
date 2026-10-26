from extraction import split
from models import Document
from detection import detect


def test_embedded_data_availability_statement_is_split_and_detected():
    flattened = (
        "Discussion text ends here. "
        "Supplementary material. The supplementary file is available online. "
        "Data availability statement. Materials are available at "
        "https://github.com/neil-stewart/stoc_dom_2. "
        "Data and code can be found at https://osf.io/7pbuz. "
        "Author contributions. Conceptualization and writing were shared. "
        "Funding statement. This work was supported by a grant."
    )
    blocks = split(flattened)
    assert any(
        block.kind == "heading" and block.text.lower() == "data availability statement"
        for block in blocks
    )
    result = detect(Document(blocks, "pdf", sum(len(block.text) for block in blocks)))
    assert result.status == "FULL_STATEMENT_FOUND"
    assert result.heading.lower() == "data availability statement"
    assert "github.com/neil-stewart/stoc_dom_2" in result.text
    assert "osf.io/7pbuz" in result.text
    assert "Author contributions" not in result.text
