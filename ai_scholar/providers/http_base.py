"""Shared plumbing for HTTP-based paper search providers.

A provider only describes its API: where to call (URL), how to build the request
(_build_params) and how to turn the response into papers (_parse_response).
Pacing, retries with backoff, headers and error handling live here, once.
"""
import logging
import threading
import time
from typing import Any, Dict, List, Optional

import requests

from ..interfaces.search_interface import ISearchProvider

logger = logging.getLogger(__name__)


class HttpSearchProvider(ISearchProvider):
    NAME = ""
    URL = ""
    SOURCE = ""  # value stored in each paper's 'source' field

    MIN_QUERY_LENGTH = 3
    MIN_INTERVAL = 1.0  # seconds between requests to this API
    MAX_RETRIES = 2  # extra attempts after the first, on 429 / 5xx / network errors
    TIMEOUT = 30
    MAX_RETRY_WAIT = 15  # never block a user request longer than this on Retry-After

    def __init__(self, api_key: Optional[str] = None, mailto: Optional[str] = None):
        self.api_key = api_key
        self.mailto = mailto
        self._last_request = 0.0
        self._lock = threading.Lock()

    # --- ISearchProvider -------------------------------------------------

    def get_provider_name(self) -> str:
        return self.NAME

    def is_available(self) -> bool:
        # No network probe: probes burn the rate limit. A failing search just returns [].
        return True

    def validate_query(self, query: str) -> bool:
        return bool(query and len(query.strip()) >= self.MIN_QUERY_LENGTH)

    def search(self, query: str, limit: int, min_year: Optional[int] = None,
               max_year: Optional[int] = None) -> List[Dict[str, Any]]:
        if not self.validate_query(query):
            return []
        query = query.strip()

        response = self._get(self._build_params(query, limit, min_year, max_year))
        if response is None:
            return []

        try:
            return self._parse_response(response, query)[:limit]
        except Exception:
            logger.exception("%s: could not parse response", self.NAME)
            return []

    # --- To implement per provider ---------------------------------------

    def _build_params(self, query: str, limit: int, min_year: Optional[int],
                      max_year: Optional[int]) -> Dict[str, Any]:
        raise NotImplementedError

    def _parse_response(self, response: requests.Response, query: str) -> List[Dict[str, Any]]:
        """Return standardised, filtered paper dicts (see _paper for the shape)."""
        raise NotImplementedError

    def _headers(self) -> Dict[str, str]:
        user_agent = f"AI-Scholar/1.0 (mailto:{self.mailto})" if self.mailto else "AI-Scholar/1.0"
        return {"User-Agent": user_agent, "Accept": "application/json"}

    # --- Shared helpers --------------------------------------------------

    def _paper(self, **fields: Any) -> Dict[str, Any]:
        """Standard paper dict; providers add their own extra fields as keyword arguments."""
        paper = {
            "title": "", "authors": "Unknown", "year": "Unknown", "abstract": "",
            "url": "", "citations": 0, "source": self.SOURCE, "provider": self.NAME,
        }
        paper.update(fields)
        return paper

    @staticmethod
    def _year_from_date(date: Any) -> Any:
        head = str(date or "")[:4]
        return int(head) if head.isdigit() else "Unknown"

    def _get(self, params: Dict[str, Any]) -> Optional[requests.Response]:
        """GET with pacing and retries. Returns the 200 response, or None after logging why not."""
        for attempt in range(self.MAX_RETRIES + 1):
            self._pace()
            try:
                response = requests.get(self.URL, params=params, headers=self._headers(),
                                        timeout=self.TIMEOUT)
            except requests.exceptions.RequestException as e:
                logger.warning("%s request failed (attempt %d): %s", self.NAME, attempt + 1, e)
                if attempt < self.MAX_RETRIES:
                    time.sleep(self._backoff(attempt))
                continue

            status = response.status_code
            if status == 200:
                return response

            retryable = status == 429 or status >= 500
            if retryable and attempt < self.MAX_RETRIES:
                wait = self._retry_wait(response, attempt)
                logger.warning("%s returned HTTP %s, retrying in %.1fs", self.NAME, status, wait)
                time.sleep(wait)
                continue

            logger.warning("%s returned HTTP %s: %s", self.NAME, status, response.text[:150])
            return None
        return None

    def _pace(self) -> None:
        with self._lock:
            wait = self.MIN_INTERVAL - (time.time() - self._last_request)
            if wait > 0:
                time.sleep(wait)
            self._last_request = time.time()

    def _backoff(self, attempt: int) -> float:
        return min(2 ** (attempt + 1), self.MAX_RETRY_WAIT)

    def _retry_wait(self, response: requests.Response, attempt: int) -> float:
        try:
            wait = float(response.headers.get("Retry-After", ""))
        except ValueError:
            wait = self._backoff(attempt)
        return min(wait, self.MAX_RETRY_WAIT)
