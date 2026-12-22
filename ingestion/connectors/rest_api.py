"""REST connector: pulls all pages from a paginated JSON API, with retries."""
import logging
import os
import time
from collections.abc import Iterator

import requests

log = logging.getLogger(__name__)
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


def _get_with_retry(session: requests.Session, url: str, params: dict,
                    max_retries: int = 5, timeout: int = 10) -> dict:
    """GET one page; on temporary failures wait and try again (exponential backoff)."""
    for attempt in range(1, max_retries + 1):
        try:
            resp = session.get(url, params=params, timeout=timeout)
            if resp.status_code in RETRYABLE_STATUS:
                raise requests.HTTPError(f"HTTP {resp.status_code}", response=resp)
            resp.raise_for_status()  # 4xx like 401 -> fail immediately, retrying won't help
            return resp.json()
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as exc:
            status = getattr(exc.response, "status_code", None)
            if status is not None and status not in RETRYABLE_STATUS:
                raise
            if attempt == max_retries:
                raise
            wait = 2 ** attempt  # 2, 4, 8, 16 seconds
            log.warning("Attempt %d failed (%s); retrying in %ds", attempt, exc, wait)
            time.sleep(wait)
    raise RuntimeError("unreachable")


def extract(cfg: dict, since: str | None = None) -> Iterator[dict]:
    """Yield records one by one across all pages. `since` = only records changed after it."""
    session = requests.Session()
    session.headers["X-API-Key"] = os.environ[cfg["auth_env"]]
    url = cfg["base_url"].rstrip("/") + cfg["endpoint"]
    page = 1
    while page is not None:
        params = {"page": page, "page_size": cfg.get("page_size", 100)}
        if since:
            params["updated_since"] = since
        body = _get_with_retry(session, url, params)
        log.info("Page %d: %d records (total %d)", page, len(body["data"]), body["total"])
        yield from body["data"]
        page = body["next_page"]
