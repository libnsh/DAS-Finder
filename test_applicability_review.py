from assessment.applicability_review import accept_applicability, amend_applicability, confirm_unclear
from assessment.models import AssessmentQueueRecord


def reviewable(**overrides):
    base=dict(corpus_id='c',openalex_id='W',publication_type_raw='article',publication_type_normalised='RESEARCH_ARTICLE',research_subtype='UNCLEAR',das_applicability='UNCLEAR',applicability_reason='Automated uncertain',applicability_evidence='Methods evidence',applicability_method='TEXT_RULE',applicability_confidence='LOW',classification_review_required=True,applicability_status='REVIEW_REQUIRED')
    base.update(overrides);return AssessmentQueueRecord(**base)


def test_accept_snapshots_and_finalises():
    r=reviewable(research_subtype='EMPIRICAL_QUANTITATIVE',das_applicability='EXPECTED',applicability_confidence='MEDIUM')
    accept_applicability(r,review_reason='Checked evidence')
    assert r.applicability_status=='FINAL' and r.classification_review_required is False
    assert r.pre_review_das_applicability=='EXPECTED' and r.applicability_method=='TEXT_RULE'


def test_amend_preserves_automated_decision():
    r=reviewable()
    amend_applicability(r,research_subtype='SECONDARY_DATA_RESEARCH',das_applicability='EXPECTED',reason='Linked EHR data',evidence='Retrospective cohort using linked EHR data',confidence='HIGH',review_reason='Human adjudication')
    assert r.pre_review_das_applicability=='UNCLEAR'
    assert r.das_applicability=='EXPECTED' and r.applicability_method=='MANUAL' and r.applicability_status=='FINAL'


def test_confirm_unclear_finalises_unclear():
    r=reviewable();confirm_unclear(r,review_reason='Evidence remains genuinely ambiguous')
    assert r.das_applicability=='UNCLEAR' and r.applicability_status=='FINAL' and r.classification_review_required is True


def test_snapshot_is_write_once():
    r=reviewable();r.pre_review_das_applicability='EXPECTED';confirm_unclear(r,review_reason='Reviewed')
    assert r.pre_review_das_applicability=='EXPECTED'
