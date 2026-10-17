from datetime import datetime, timezone
from config import APP_VERSION, INSTITUTION_NAME, INSTITUTION_OPENALEX_ID

def create_manifest(year, query_url, expected_count, retrieved_count, unique_count, complete, usage):
    return {
        "corpus_id": f"leeds_{year}",
        "institution": INSTITUTION_NAME,
        "openalex_institution_id": INSTITUTION_OPENALEX_ID,
        "publication_year": year,
        "work_type": "article",
        "query_url": query_url,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "openalex_count": expected_count,
        "retrieved_count": retrieved_count,
        "unique_count": unique_count,
        "complete": bool(complete),
        "api_usage": {
            "requests": usage.requests,
            "successful_requests": usage.successful_requests,
            "failed_requests": usage.failed_requests,
            "retries": usage.retries,
            "records_received": usage.records_received,
            "reported_cost_usd": usage.reported_cost_usd,
        },
        "das_finder_version": APP_VERSION,
    }
