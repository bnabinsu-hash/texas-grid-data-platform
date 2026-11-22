"""Small HTTP helper with retries that never prints secrets."""
import logging
import time

import requests

log = logging.getLogger(__name__)
HEADERS = {"User-Agent": "texas-grid-data-platform (github.com/bnabinsu-hash)"}


class FetchError(RuntimeError):
    pass


def get_json(url: str, params: dict, attempts: int = 5, timeout: int = 120):
    for i in range(1, attempts + 1):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=timeout)
        except requests.RequestException as e:
            reason = type(e).__name__          # not str(e): it can contain the full URL + key
        else:
            if r.status_code == 200:
                return r.json()
            reason = f"HTTP {r.status_code}: {r.text[:300]}"
            if r.status_code in (400, 401, 403, 404):
                raise FetchError(f"{url} -> {reason}")
        if i == attempts:
            raise FetchError(f"{url} failed after {attempts} attempts ({reason})")
        wait = min(60, 5 * 2 ** (i - 1))
        log.warning("request to %s failed (%s); retry %d in %ss", url, reason, i, wait)
        time.sleep(wait)
