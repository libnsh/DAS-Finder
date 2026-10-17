import csv, json
from dataclasses import asdict
from pathlib import Path
from config import DATA_DIR

LIST_FIELDS = {"authors", "authorships", "institution_ids", "raw_affiliation_strings"}

def paths_for(year):
    return {
        "csv": DATA_DIR / f"leeds_{year}_corpus.csv",
        "raw": DATA_DIR / f"leeds_{year}_openalex.json",
        "manifest": DATA_DIR / f"leeds_{year}_manifest.json",
    }

def save_corpus(year, raw_works, records, manifest):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    p = paths_for(year)
    p["raw"].write_text(json.dumps(raw_works, ensure_ascii=False, indent=2), encoding="utf-8")
    p["manifest"].write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    rows = []
    for r in records:
        row = asdict(r)
        row["corpus_id"] = manifest["corpus_id"]
        row["openalex_query_url"] = manifest["query_url"]
        row["openalex_retrieved_at"] = manifest["retrieved_at"]
        for field in LIST_FIELDS:
            row[field] = json.dumps(row[field], ensure_ascii=False)
        rows.append(row)
    if rows:
        with p["csv"].open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader(); writer.writerows(rows)
    return p

def load_saved(year):
    p = paths_for(year)
    if not all(x.exists() for x in p.values()):
        return None
    return {
        "raw": json.loads(p["raw"].read_text(encoding="utf-8")),
        "manifest": json.loads(p["manifest"].read_text(encoding="utf-8")),
        "paths": p,
    }
