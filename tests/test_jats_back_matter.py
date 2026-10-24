from extraction import jats_document
from detection import detect


def test_back_matter_data_availability_is_preserved_and_detected():
    xml=b'''<?xml version="1.0"?><article><body><sec><title>Results</title><p>Results text.</p></sec></body><back><sec sec-type="data-availability"><title>Data availability</title><p>The data supporting this study are available at https://example.org/data.</p></sec><ref-list><title>References</title><ref><mixed-citation>Ignored citation.</mixed-citation></ref></ref-list></back></article>'''
    doc=jats_document(xml)
    assert any(b.kind=='heading' and b.text.lower()=='data availability' for b in doc.blocks)
    result=detect(doc)
    assert result.status=='FULL_STATEMENT_FOUND'
    assert result.heading=='data availability'
    assert 'example.org/data' in result.text
