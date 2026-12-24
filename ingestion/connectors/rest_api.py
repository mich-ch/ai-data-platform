"""REST connector: pulls all pages from a paginated JSON API, with retries."""
import logging
import os
import time
from collections.abc import Iterator

import requests

# Prints progress messages in the terminal
log = logging.getLogger(__name__)
# Temporary problems worth another try: too many requests (429) and server errors (5xx)
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


def _get_with_retry(session: requests.Session, url: str, params: dict,
                    max_retries: int = 5, timeout: int = 10) -> dict:
    """GET one page; on temporary failures wait and try again (exponential backoff)."""
    # Try up to 5 times
    for attempt in range(1, max_retries + 1):
        try:
            # Call the API; stop waiting for an answer after 10 seconds
            resp = session.get(url, params=params, timeout=timeout)
            # Temporary problem: raise an error, so the except block below can retry
            if resp.status_code in RETRYABLE_STATUS:
                raise requests.HTTPError(f"HTTP {resp.status_code}", response=resp)
            resp.raise_for_status()  # 4xx like 401 -> fail immediately, retrying won't help
            # Success: turn the JSON answer into a Python dict and leave the function
            return resp.json()
        # We land here if there was no connection, no answer in time, or an error status
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as exc:
            # The error status, or None if the server never answered
            status = getattr(exc.response, "status_code", None)
            # A permanent problem, such as a wrong key: stop now, do not retry
            if status is not None and status not in RETRYABLE_STATUS:
                raise
            # That was the last attempt: give up and pass the error to run.py
            if attempt == max_retries:
                raise
            # Wait longer each time, so a struggling server can recover, then loop and try again
            wait = 2 ** attempt  # 2, 4, 8, 16 seconds
            log.warning("Attempt %d failed (%s); retrying in %ds", attempt, exc, wait)
            time.sleep(wait)
    # Safety net: the loop always returns or raises before this line
    raise RuntimeError("unreachable")


def extract(cfg: dict, since: str | None = None) -> Iterator[dict]:
    """Yield records one by one across all pages. `since` = only records changed after it."""
    # 1) One session for all the pages, so the connection is reused
    session = requests.Session()
    # 2) Attach the API key to every request; sources.yaml holds its name, .env holds its value
    session.headers["X-API-Key"] = os.environ[cfg["auth_env"]]
    # 3) Build the address: http://localhost:8000 + /hcps
    #    If sources.yaml names a base_url_env and that variable is set (Airflow sets CRM_BASE_URL), it wins
    base_url = os.environ.get(cfg.get("base_url_env", ""), cfg["base_url"])
    url = base_url.rstrip("/") + cfg["endpoint"]
    # 4) Start at page 1 and continue until the API says there is no next page
    page = 1
    while page is not None:
        # Which page we want, and how many records on it
        params = {"page": page, "page_size": cfg.get("page_size", 100)}
        # Incremental load: ask only for records changed after the bookmark
        if since:
            params["updated_since"] = since
        # 5) Get one page, using the retry function above
        body = _get_with_retry(session, url, params)
        log.info("Page %d: %d records (total %d)", page, len(body["data"]), body["total"])
        # 6) Hand the records of this page to run.py, one by one
        yield from body["data"]
        # 7) Move to the next page; None ends the loop
        page = body["next_page"]
