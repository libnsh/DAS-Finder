# DAS Finder 5.0-alpha

Corpus-first experimental build for retrieving and freezing an annual University of Leeds article corpus from OpenAlex.

## Run

Optional: set `OPENALEX_API_KEY` in your environment.

```powershell
python -m pip install -r requirements.txt
streamlit run app.py
```

## Outputs

For a year such as 2025 the app writes, only after a complete retrieval:

- `data/leeds_2025_corpus.csv`
- `data/leeds_2025_openalex.json`
- `data/leeds_2025_manifest.json`

This alpha intentionally does not modify or connect the existing v4 DAS detector.
