from typing import List, Optional, Dict, Any
import logging
import threading
import time

import requests

from ..interfaces.search_interface import ISearchProvider

logger = logging.getLogger(__name__)


class COREProvider(ISearchProvider):
    """CORE (COnnecting REpositories) search provider using the v3 /search/works endpoint"""

    SEARCH_URL = "https://api.core.ac.uk/v3/search/works"
    MIN_QUERY_LENGTH = 3
    REQUEST_TIMEOUT = 30
    MAX_RETRIES = 2
    MIN_INTERVAL = 1.0  # seconds between requests; CORE's free tier is strictly rate limited
    MAX_BACKOFF = 15  # never block a user request longer than this on Retry-After

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key
        self._last_request = 0.0
        self._lock = threading.Lock()

    def get_provider_name(self) -> str:
        return "CORE"

    def validate_query(self, query: str) -> bool:
        return bool(query and len(query.strip()) >= self.MIN_QUERY_LENGTH)

    def is_available(self) -> bool:
        # No network probe: probes burn the rate limit. Searches degrade to [] on failure.
        return bool(self.api_key)

    def search(self, query: str, limit: int, min_year: Optional[int] = None,
               max_year: Optional[int] = None) -> List[Dict[str, Any]]:
        if not self.validate_query(query):
            return []

        params = {
            'q': self._build_query(query.strip(), min_year, max_year),
            'limit': min(max(limit, 1), 100),
        }
        response = self._request(params)
        if response is None:
            return []

        try:
            results = response.json().get('results', [])
        except ValueError:
            logger.warning("CORE returned invalid JSON")
            return []

        papers = [self._standardize(p) for p in results]
        return [p for p in papers if p][:limit]

    def _build_query(self, query: str, min_year: Optional[int], max_year: Optional[int]) -> str:
        clauses = [query]
        if min_year:
            clauses.append(f"yearPublished>={int(min_year)}")
        if max_year:
            clauses.append(f"yearPublished<={int(max_year)}")
        return " AND ".join(clauses)

    def _request(self, params: Dict[str, Any]) -> Optional[requests.Response]:
        headers = {'Accept': 'application/json'}
        if self.api_key:
            headers['Authorization'] = f'Bearer {self.api_key}'

        for attempt in range(self.MAX_RETRIES + 1):
            with self._lock:
                wait = self.MIN_INTERVAL - (time.time() - self._last_request)
                if wait > 0:
                    time.sleep(wait)
                self._last_request = time.time()

            try:
                response = requests.get(self.SEARCH_URL, params=params, headers=headers,
                                        timeout=self.REQUEST_TIMEOUT)
            except requests.exceptions.RequestException as e:
                logger.warning("CORE request failed: %s", e)
                return None

            if response.status_code == 200:
                return response
            if response.status_code == 429 and attempt < self.MAX_RETRIES:
                delay = self._retry_delay(response, attempt)
                logger.warning("CORE rate limited, retrying in %.1fs", delay)
                time.sleep(delay)
                continue

            logger.warning("CORE returned HTTP %s", response.status_code)
            return None
        return None

    def _retry_delay(self, response: requests.Response, attempt: int) -> float:
        try:
            delay = float(response.headers.get('Retry-After', ''))
        except ValueError:
            delay = 2 ** (attempt + 1)
        return min(delay, self.MAX_BACKOFF)

    def _standardize(self, paper: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        title = (paper.get('title') or '').strip()
        if not title:
            return None

        authors = ', '.join(
            a.get('name', '') for a in paper.get('authors') or [] if isinstance(a, dict) and a.get('name')
        ) or 'Unknown'
        doi = paper.get('doi') or ''
        url = paper.get('downloadUrl') or (f"https://doi.org/{doi}" if doi else '')
        year = paper.get('yearPublished')
        if not year:
            date = paper.get('publishedDate') or paper.get('depositedDate') or ''
            year = int(date[:4]) if date[:4].isdigit() else 'Unknown'

        return {
            'title': title,
            'authors': authors,
            'year': year,
            'abstract': paper.get('abstract') or '',
            'url': url,
            'citations': paper.get('citationCount') or 0,
            'source': 'core',
            'provider': self.get_provider_name(),
            'doi': doi,
            'core_id': paper.get('id', ''),
        }
