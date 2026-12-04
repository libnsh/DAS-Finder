from types import SimpleNamespace

import pytest

from assessment.adapter import (
    _applicability_source,
    _select_applicability_evidence,
    apply_pass1_applicability_evidence,
)
from assessment.models import AssessmentQueueRecord


def record(**kwargs):
    base = dict(corpus_id='test', openalex_id='W1', title='Test article', work_type='article')
    base.update(kwargs)
    return AssessmentQueueRecord(**base)


def result(**kwargs):
    base = dict(
        classification_text_preview=None,
        extracted_text_preview=None,
        publisher_type_normalised=None,
        fulltext_source='doi_publisher',
        fulltext_format='html',
        retrieval_url='https://publisher.example/article',
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


def test_tier_a_section_preview_plus_publisher_type():
    r = record()
    x = result(classification_text_preview='Methods. ' + ('Research methods. ' * 20), publisher_type_normalised='DATA_PAPER')
    text, source, tier = _select_applicability_evidence(r, x)
    assert tier == 'A'
    assert source == 'PUBLISHER_HTML'
    assert text.startswith('Methods.')


def test_tier_b_section_preview_only():
    r = record()
    x = result(classification_text_preview='Methods. ' + ('Cohort methods. ' * 20))
    text, source, tier = _select_applicability_evidence(r, x)
    assert tier == 'B'
    assert source == 'PUBLISHER_HTML'
    assert text


def test_tier_c_generic_preview():
    r = record()
    x = result(extracted_text_preview='Generic article text. ' * 40)
    text, source, tier = _select_applicability_evidence(r, x)
    assert tier == 'C'
    assert source == 'PUBLISHER_HTML'
    assert len(text) >= 500


def test_tier_d_publisher_type_only():
    r = record()
    x = result(publisher_type_normalised='REVIEW_ARTICLE')
    assert _select_applicability_evidence(r, x) == (None, 'METADATA', 'D')


def test_tier_e_title_or_work_type_only():
    r = record()
    x = result()
    assert _select_applicability_evidence(r, x) == (None, 'METADATA', 'E')


def test_tier_f_no_evidence():
    r = record(title=None, work_type=None)
    x = result()
    assert _select_applicability_evidence(r, x) == (None, None, 'F')


def test_stronger_existing_evidence_not_replaced():
    r = record(applicability_text='Strong methods', applicability_evidence_source='JATS', applicability_evidence_tier='B')
    x = result(extracted_text_preview='Generic text. ' * 50)
    apply_pass1_applicability_evidence(r, x)
    assert r.applicability_text == 'Strong methods'
    assert r.applicability_evidence_source == 'JATS'
    assert r.applicability_evidence_tier == 'B'


def test_stronger_new_evidence_replaces_existing():
    r = record(applicability_text='Generic old evidence', applicability_evidence_source='PDF', applicability_evidence_tier='C')
    x = result(classification_text_preview='Methods. ' + ('Detailed methods. ' * 20))
    apply_pass1_applicability_evidence(r, x)
    assert r.applicability_evidence_tier == 'B'
    assert r.applicability_evidence_source == 'PUBLISHER_HTML'
    assert r.applicability_text.startswith('Methods.')


def test_pass1_does_not_change_classification_or_status():
    r = record(
        research_subtype='EMPIRICAL_QUANTITATIVE',
        das_applicability='EXPECTED',
        applicability_reason='Existing reason',
        applicability_method='TEXT_RULE',
        applicability_confidence='MEDIUM',
        classification_review_required=True,
        applicability_status='REVIEW_REQUIRED',
    )
    before = {k: getattr(r, k) for k in (
        'research_subtype','das_applicability','applicability_reason',
        'applicability_method','applicability_confidence',
        'classification_review_required','applicability_status')}
    x = result(classification_text_preview='Methods. ' + ('Study methods. ' * 20))
    apply_pass1_applicability_evidence(r, x)
    after = {k: getattr(r, k) for k in before}
    assert after == before


@pytest.mark.parametrize('fmt,source,url,expected', [
    ('jats_xml','publisher','https://x','JATS'),
    ('elsevier_xml','elsevier_article_api','https://x','PUBLISHER_API'),
    ('html','doi_publisher','https://x','PUBLISHER_HTML'),
    ('html','openalex_repository','https://eprints.example/x','REPOSITORY_HTML'),
    ('pdf','doi_publisher','https://x','PDF'),
    ('pdf','openalex_repository','https://eprints.example/x','REPOSITORY_PDF'),
])
def test_source_mapping(fmt, source, url, expected):
    x=result(fulltext_format=fmt,fulltext_source=source,retrieval_url=url)
    assert _applicability_source(x) == expected
