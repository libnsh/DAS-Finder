from extraction import jats_document

def test_jats_preserves_heading_and_paragraph():
 xml=b'''<?xml version="1.0"?><article><body><sec><title>Data availability</title><p>The data are available at https://example.org/data.</p></sec><sec><title>References</title><p>Ignored reference matter.</p></sec></body></article>'''
 doc=jats_document(xml)
 assert doc.format=='jats_xml'
 assert any(b.kind=='heading' and b.text.lower()=='data availability' for b in doc.blocks)
 assert any(b.kind=='paragraph' and 'example.org/data' in b.text for b in doc.blocks)
 assert doc.raw_characters>40
