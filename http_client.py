"""Shared bounded HTTP client with polite pacing and bounded 429 retries."""
import random
import time

import requests

DEFAULT_CONNECT_TIMEOUT = 15
DEFAULT_READ_TIMEOUT = 45
DEFAULT_TIMEOUT = (DEFAULT_CONNECT_TIMEOUT, DEFAULT_READ_TIMEOUT)


class Client:
    def __init__(self):
        self.s = requests.Session()
        self.last = 0.0

    def get(self, *args, **kwargs):
        """GET with finite connect/read timeouts and bounded 429 handling.

        Callers may override ``timeout`` explicitly. If they do not, every
        network request is bounded by DEFAULT_TIMEOUT.
        """
        max_429_retries = kwargs.pop("max_429_retries", 4)
        base_backoff = kwargs.pop("base_backoff", 2.0)
        kwargs.setdefault("timeout", DEFAULT_TIMEOUT)

        for attempt in range(max_429_retries + 1):
            wait = 0.35 - (time.monotonic() - self.last)
            if wait > 0:
                time.sleep(wait)

            # ConnectTimeout, ReadTimeout, ConnectionError and other request
            # failures deliberately propagate to the per-source retrieval
            # boundary, where that source is recorded and discovery continues.
            response = self.s.get(*args, **kwargs)
            self.last = time.monotonic()

            if response.status_code != 429:
                response.raise_for_status()
                return response

            if attempt >= max_429_retries:
                response.raise_for_status()

            retry_after = response.headers.get("Retry-After")
            if retry_after:
                try:
                    delay = float(retry_after)
                except ValueError:
                    delay = base_backoff * (2 ** attempt)
            else:
                delay = base_backoff * (2 ** attempt)

            delay += random.uniform(0, 0.5)
            time.sleep(delay)

        raise RuntimeError("HTTP retry loop ended unexpectedly")


CLIENT = Client()
