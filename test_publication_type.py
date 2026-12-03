from publication_type import *

def test_jats_research():
    r=extract_publication_type(jats_article_type='research-article'); assert r.normalised_type=='RESEARCH_ARTICLE' and r.source=='JATS_ARTICLE_TYPE'
def test_data_description():
    r=extract_publication_type(jats_subjects=['Climate science','Data description article']); assert r.normalised_type=='DATA_PAPER'
def test_systematic_vs_review():
    assert normalise_publication_type('Systematic Review')=='SYSTEMATIC_REVIEW'; assert normalise_publication_type('Review')=='REVIEW_ARTICLE'
def test_other_preserves_guideline():
    r=extract_publication_type(visible_label='Guideline'); assert r.raw_type=='Guideline' and r.normalised_type=='OTHER'
def test_consensus_beats_openalex_review_and_conflicts():
    r=extract_publication_type(visible_label='Consensus Statement',openalex_type='review'); assert r.raw_type=='Consensus Statement' and r.conflict is True
def test_openalex_review_fallback():
    r=extract_publication_type(openalex_type='review'); assert r.normalised_type=='REVIEW_ARTICLE' and r.source=='OPENALEX'
def test_openalex_article_is_unresolved():
    r=extract_publication_type(openalex_type='article'); assert r.normalised_type is None
def test_disciplinary_subject_ignored():
    r=extract_publication_type(jats_subjects=['Climate science']); assert r.normalised_type is None
def test_scholarlyarticle_jsonld_ignored():
    r=extract_publication_type(jsonld={'@type':'ScholarlyArticle'}); assert r.normalised_type is None
def test_meta():
    r=extract_publication_type(publisher_meta={'citation_article_type':'Systematic Review'}); assert r.normalised_type=='SYSTEMATIC_REVIEW'
def test_unrelated_meta_ignored():
    r=extract_publication_type(publisher_meta={'description':'systematic review'}); assert r.normalised_type is None
