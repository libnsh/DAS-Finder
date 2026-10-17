import random
import time

import requests


class Client:
    def __init__(self):
        self.s = requests.Session()
        self.last = 0.0

    def get(self, *args, **kwargs):
        max_429_retries = kwargs.pop('max_429_retries', 4)
        base_backoff = kwargs.pop('base_backoff', 2.0)

        for attempt in range(max_429_retries + 1):
            wait = 0.35 - (time.monotonic() - self.last)
            if wait > 0:
                time.sleep(wait)

            response = self.s.get(*args, **kwargs)
            self.last = time.monotonic()

            if response.status_code != 429:
                response.raise_for_status()
                return response

            if attempt >= max_429_retries:
                response.raise_for_status()

            retry_after = response.headers.get('Retry-After')
            if retry_after:
                try:
                    delay = float(retry_after)
                except ValueError:
                    delay = base_backoff * (2 ** attempt)
            else:
                delay = base_backoff * (2 ** attempt)

            delay += random.uniform(0, 0.5)
            time.sleep(delay)

        raise RuntimeError('HTTP retry loop ended unexpectedly')


CLIENT = Client()
