import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from cache_store import content_path
from extraction import pdf_document, tei_document, html_document
from http_client import CLIENT, DEFAULT_TIMEOUT

H = {
    'User-Agent': 'DASFinder/4.0-experimental',
    'Accept': 'text/html,application/xml,application/pdf;q=.9,*/*;q=.5',
}
SUPPLEMENT_TERMS = (
    'data supplement',
    'supplementary data',
    'supporting data',
)


def supplement_evidence(data, fmt, base_url=''):
    """Return explicit supplement-labelled links without inferring DAS/data content."""
    if fmt not in {'html', 'tei_xml'}:
        return False, [], []
    try:
        parser = 'xml' if fmt == 'tei_xml' else 'lxml'
        soup = BeautifulSoup(data, parser)
        links, labels = [], []
        for a in soup.find_all('a', href=True):
            label = ' '.join(a.stripped_strings).strip()
            parent_text = a.parent.get_text(' ', strip=True) if a.parent else label
            context = ' '.join(parent_text.split())
            searchable = f'{label} {context}'.lower()
            if any(term in searchable for term in SUPPLEMENT_TERMS):
                href = urljoin(base_url, a.get('href'))
                if href and href not in links:
                    links.append(href)
                if label and label not in labels:
                    labels.append(label)
        return bool(links or labels), links, labels
    except Exception:
        return False, [], []


def retrieve_source(c, key=''):
    """Retrieve one candidate without allowing a source timeout to escape.

    A timed-out source returns a normal failed analysis. pipeline.process_one
    already records that failure and continues to the next candidate.
    """
    url = c['url']
    fmt = c['format']
    p = content_path(url, fmt)
    hit = p.exists()
    base = {
        'document': None,
        'source': c['source'],
        'format': fmt,
        'url': url,
        'error': '',
        'http_status': None,
        'failure_class': '',
        'cache_hit': hit,
        'article_like': False,
        'fulltext_complete': False,
        'supplementary_material_available': False,
        'supplementary_material_links': [],
        'supplementary_material_labels': [],
    }
    try:
        if hit:
            data = p.read_bytes()
        else:
            h = dict(H)
            h.update(c.get('headers') or {})
            params = {'api_key': key} if key and 'content.openalex.org' in url else None
            r = CLIENT.get(
                url,
                headers=h,
                params=params,
                timeout=DEFAULT_TIMEOUT,
                allow_redirects=True,
            )
            data = r.content
            base['url'] = r.url
            if len(data) > 200:
                p.write_bytes(data)

        if data[:4] == b'%PDF':
            fmt = 'pdf'
        elif data[:2] == b'\x1f\x8b' or data.lstrip().startswith(b'<?xml'):
            fmt = 'tei_xml'

        supp, supp_links, supp_labels = supplement_evidence(data, fmt, base['url'])
        base.update(
            supplementary_material_available=supp,
            supplementary_material_links=supp_links,
            supplementary_material_labels=supp_labels,
        )
        doc = (
            pdf_document(data) if fmt == 'pdf'
            else tei_document(data) if fmt == 'tei_xml'
            else html_document(data)
        )
        if doc.raw_characters < 500:
            raise ValueError('too little structured text')
        base.update(
            document=doc,
            format=fmt,
            article_like=True,
            fulltext_complete=True,
        )
        return base

    except requests.exceptions.Timeout as exc:
        base.update(
            error=f'{type(exc).__name__}: {exc}',
            failure_class='RETRIEVAL_TIMEOUT',
        )
        return base
    except requests.exceptions.ConnectionError as exc:
        base.update(
            error=f'{type(exc).__name__}: {exc}',
            failure_class='CONNECTION_FAILED',
        )
        return base
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else None
        base.update(
            error=str(exc),
            http_status=status,
            failure_class={
                403: 'PUBLISHER_BLOCKED_403',
                404: 'LOCATION_NOT_FOUND_404',
                429: 'RATE_LIMITED',
            }.get(status, 'HTTP_RETRIEVAL_ERROR'),
        )
        return base
    except requests.exceptions.RequestException as exc:
        base.update(
            error=f'{type(exc).__name__}: {exc}',
            failure_class='HTTP_RETRIEVAL_ERROR',
        )
        return base
    except Exception as exc:
        base.update(
            error=f'{type(exc).__name__}: {exc}',
            failure_class='CONTENT_RETRIEVAL_FAILED',
        )
        return base
