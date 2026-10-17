from corpus.models import CorpusRecord

def normalise_work(work: dict) -> CorpusRecord:
    primary = work.get("primary_location") or {}
    source = primary.get("source") or {}
    oa = work.get("open_access") or {}
    best = work.get("best_oa_location") or {}
    authorships = work.get("authorships") or []

    authors, institution_ids, affiliations = [], [], []
    for a in authorships:
        author = a.get("author") or {}
        if author.get("display_name"):
            authors.append(author["display_name"])
        for inst in a.get("institutions") or []:
            if inst.get("id"):
                institution_ids.append(inst["id"])
        for aff in a.get("raw_affiliation_strings") or []:
            if aff:
                affiliations.append(aff)

    landing = primary.get("landing_page_url") or best.get("landing_page_url")
    pdf = best.get("pdf_url") or primary.get("pdf_url")
    wid = work.get("id") or ""
    return CorpusRecord(
        openalex_id=wid,
        doi=work.get("doi"),
        title=work.get("title") or work.get("display_name") or "",
        publication_year=work.get("publication_year"),
        publication_date=work.get("publication_date"),
        work_type=work.get("type"),
        source_title=source.get("display_name"),
        publisher=source.get("host_organization_name"),
        issn_l=source.get("issn_l"),
        authors=authors,
        authorships=authorships,
        institution_ids=sorted(set(institution_ids)),
        raw_affiliation_strings=sorted(set(affiliations)),
        is_oa=oa.get("is_oa"),
        oa_status=oa.get("oa_status"),
        landing_page_url=landing,
        pdf_url=pdf,
        openalex_url=wid,
    )

def normalise_corpus(works: list[dict]) -> list[CorpusRecord]:
    return [normalise_work(w) for w in works]
