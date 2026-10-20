"""Regression tests ensuring one timed-out source cannot arrest discovery."""
import requests

import fulltext
from http_client import Client, DEFAULT_TIMEOUT


def test_client_applies_default_timeout(monkeypatch):
    client = Client()
    observed = {}

    class Response:
        status_code = 200
        headers = {}
        def raise_for_status(self):
            return None

    def fake_get(*args, **kwargs):
        observed['timeout'] = kwargs.get('timeout')
        return Response()

    monkeypatch.setattr(client.s, 'get', fake_get)
    client.get('https://example.test/article')
    assert observed['timeout'] == DEFAULT_TIMEOUT


def test_retrieve_source_converts_read_timeout_to_failed_analysis(monkeypatch, tmp_path):
    monkeypatch.setattr(fulltext, 'content_path', lambda url, fmt: tmp_path / 'missing.bin')

    def timeout(*args, **kwargs):
        raise requests.exceptions.ReadTimeout('simulated stalled source')

    monkeypatch.setattr(fulltext.CLIENT, 'get', timeout)
    result = fulltext.retrieve_source({
        'url': 'https://example.test/stalled',
        'source': 'openalex_oa',
        'format': 'html',
        'headers': {},
    })

    assert result['document'] is None
    assert result['failure_class'] == 'RETRIEVAL_TIMEOUT'
    assert 'ReadTimeout' in result['error']


def test_retrieve_source_converts_connection_error(monkeypatch, tmp_path):
    monkeypatch.setattr(fulltext, 'content_path', lambda url, fmt: tmp_path / 'missing.bin')

    def fail(*args, **kwargs):
        raise requests.exceptions.ConnectionError('simulated connection failure')

    monkeypatch.setattr(fulltext.CLIENT, 'get', fail)
    result = fulltext.retrieve_source({
        'url': 'https://example.test/unreachable',
        'source': 'doi_publisher',
        'format': 'html',
        'headers': {},
    })

    assert result['document'] is None
    assert result['failure_class'] == 'CONNECTION_FAILED'
