from pathlib import Path
import os

APP_NAME = "DAS Finder"
APP_VERSION = "5.0-alpha"
OPENALEX_BASE_URL = "https://api.openalex.org"
OPENALEX_PER_PAGE = 100
OPENALEX_API_KEY = os.getenv("OPENALEX_API_KEY", "")
INSTITUTION_NAME = "University of Leeds"
INSTITUTION_OPENALEX_ID = "I130828816"
DEFAULT_YEAR = 2025
ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
CACHE_DIR = ROOT / "cache"
