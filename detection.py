import re
from models import Detection

# Controlled headings are matched only as headings (including reconstructed
# PDF/XML headings), never as unrestricted phrases in ordinary prose.
HEADINGS = [
    "data, materials, and software availability",
    "data materials and software availability",
    "data availability statement",
    "research data",
    "data availability",
    "data accessibility",
    "data access statement",
    "availability of data and materials",
    "availability of data",
    "availability statement",
    "data and code availability",
    "code and data availability",
    "data and code availability statement",
    "code and data availability statement",
    "code availability",
    "code availability statement",
    "data and software availability",
    "software and data availability",
    "data and materials availability",
    "data sharing statement",
    "data sharing",
    "resource availability",
    "research data availability",
]

STOP = {
    "references",
    "bibliography",
    "peer review",
    "peer review history",
    "funding",
    "acknowledgements",
    "acknowledgments",
    "author contributions",
    "authors contributions",
    "competing interests",
    "conflict of interest",
    "conflicts of interest",
    "ethics statement",
    "declarations",
    "ethics",
    "orcid",
}


def canon(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def compact(s):
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def strip_prefix(s):
    return re.sub(
        r"(?i)^\s*(?:section\s+)?\d+(?:\.\d+)*\s*[:.)-]?\s*",
        "",
        s or "",
    ).strip()


def heading_match(s):
    """Return an exact controlled heading after normalization."""
    c = compact(strip_prefix(s).rstrip(":.-–—|"))
    return next((h for h in HEADINGS if c == compact(h)), None)


def reconstructed_heading(s):
    """Return a controlled heading from a short, damaged PDF/XML string."""
    raw = strip_prefix(s or "").strip(" :.-–—|")
    if not raw or len(raw) > 120:
        return None
    h = heading_match(raw)
    if h:
        return h
    repaired = re.sub("\u00ad", "", raw)
    repaired = re.sub(r"(?<=[A-Za-z])-\s*(?=[a-z])", "", repaired)
    repaired = re.sub(r"\s+", " ", repaired).strip()
    return heading_match(repaired)


def stop_match(s):
    return canon(strip_prefix(s).rstrip(":")) in {canon(x) for x in STOP}


PROP = [
    r"\b(?:the\s+)?data\s+(?:presented|generated|created|collected|used|analysed|analyzed|supporting|underlying)\s+(?:in|during|for|by|from)\s+(?:this|the current|our)\s+(?:study|article|work|research|manuscript)\b[^.\n]{0,240}\b(?:available|accessible|deposited|archived|included|provided)\b",
    r"\b(?:the\s+)?data\s+that\s+support(?:s)?\s+the\s+findings\s+of\s+this\s+study\b[^.\n]{0,240}\b(?:available|accessible|deposited|archived|included|provided)\b",
    r"\b(?:data(?!\s+(?:analysis|processing|extraction|sequencing|preparation|collection|interpretation)\b)|datasets?|source code|model code)\b[^.\n]{0,120}\b(?:are|is|were|was|will be|can be|may be|have been|has been)\s+(?:openly\s+)?(?:available|accessible|deposited|archived|included|provided)\s+(?:at|from|in|via|upon|on|through|within)\b",
    r"\b(?:data|datasets?)\b[^.\n]{0,100}\bavailable\s+from\s+(?:the\s+)?(?:authors?|corresponding author)\b[^.\n]{0,100}\b(?:on|upon)\s+(?:reasonable\s+)?request\b",
    r"\b(?:data|datasets?)\s+(?:are|is|may be)\s+not\s+publicly\s+available\b",
    r"\bdata sharing\s+(?:is\s+)?not applicable\b",
    r"\bno\s+(?:new\s+)?(?:data|datasets?)\s+(?:were|was)\s+(?:generated|created|collected|analysed|analyzed)\b",
]


def proposition(s):
    return any(re.search(p, s or "", re.I | re.S) for p in PROP)


# Nature Portfolio's standard "Online content" paragraph is a navigation
# pointer to article components. It is not itself a DAS and must not become a
# fallback candidate merely because it mentions data/code availability.
def nature_online_content_pointer(s):
    c = canon(s)
    if "statements of data and code availability" not in c:
        return False
    navigation_markers = (
        "online content",
        "nature portfolio reporting summaries",
        "source data",
        "extended data",
        "supplementary information",
        "peer review information",
        "details of author contributions",
    )
    marker_count = sum(marker in c for marker in navigation_markers)
    return marker_count >= 3 and bool(re.search(r"https?\s+doi\s+org|doi org", c))


def priority(h):
    h = canon(h)
    if h in {"data availability", "data availability statement", "data accessibility", "data sharing"}:
        return 100
    if "data and code" in h or "code and data" in h:
        return 95
    if h in {
        "availability statement",
        "availability of data",
        "availability of data and materials",
        "data sharing statement",
    }:
        return 90
    if "code availability" in h:
        return 40
    return 80


def _heading_requires_proposition(h):
    """Broad/generic headings require an article-specific access proposition."""
    return canon(h) in {
        "availability statement",
        "data sharing",
        "data sharing statement",
        "research data",
        "resource availability",
    }


def detect(doc):
    phrase = False
    candidates = []
    rejected = []

    for i, block in enumerate(doc.blocks):
        text = block.text or ""
        phrase |= bool(
            re.search(
                r"(?i)data availability|data accessibility|availability statement|availability of data|data sharing|data access",
                text,
            )
        )
        heading = heading_match(text) if block.kind == "heading" else None
        if not heading:
            continue

        parts = []
        for following in doc.blocks[i + 1 :]:
            if (
                following.kind == "heading"
                or heading_match(following.text)
                or stop_match(following.text)
            ):
                break
            parts.append(following.text)
            if sum(map(len, parts)) > 3000:
                break

        statement = "\n\n".join(parts).strip()
        if not statement:
            continue

        if nature_online_content_pointer(statement):
            rejected.append(f"{heading}: Nature Online content pointer")
            continue

        if _heading_requires_proposition(heading) and not proposition(statement):
            rejected.append(f"{heading}: proposition not validated")
            continue

        candidates.append(
            (heading, statement, "structured_or_reconstructed_heading")
        )

    if candidates:
        heading, text, method = max(
            candidates,
            key=lambda item: (
                priority(item[0]),
                proposition(item[1]),
                -len(item[1]),
            ),
        )
        return Detection(
            "FULL_STATEMENT_FOUND",
            True,
            heading,
            text,
            method,
            len(candidates),
            " | ".join(item[0] for item in candidates),
            rejected_candidates=" | ".join(rejected),
            contains_data_availability_phrase=phrase,
        )

    fallback = []
    for block in doc.blocks:
        if block.kind != "paragraph":
            continue
        if nature_online_content_pointer(block.text):
            rejected.append("Nature Online content pointer")
            continue
        if proposition(block.text):
            fallback.append(block.text)

    if fallback:
        return Detection(
            "POSSIBLE_STATEMENT",
            True,
            text=min(fallback, key=len),
            method="validated_proposition",
            candidate_count=len(fallback),
            fallback_candidates=" | ".join(fallback[:4]),
            rejected_candidates=" | ".join(rejected),
            contains_data_availability_phrase=phrase,
        )

    return Detection(
        rejected_candidates=" | ".join(rejected),
        rejection_reason=(
            "No explicit DAS heading or validated article-specific "
            "availability proposition"
        ),
        contains_data_availability_phrase=phrase,
    )
