from typing import Any, Dict, List, Optional

import requests

from .http_base import HttpSearchProvider


class COREProvider(HttpSearchProvider):
    """CORE v3 /search/works (open-access repository papers; no citation counts)."""

    NAME = "CORE"
    SOURCE = "core"
    URL = "https://api.core.ac.uk/v3/search/works"
    MIN_INTERVAL = 1.0  # CORE's free tier is strictly rate limited
    MAX_PER_REQUEST = 100

    def __init__(self, api_key: Optional[str] = None):
        super().__init__(api_key=api_key)

    def is_available(self) -> bool:
        return bool(self.api_key)

    def _headers(self) -> Dict[str, str]:
        headers = super()._headers()
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _build_params(self, query: str, limit: int, min_year: Optional[int],
                      max_year: Optional[int]) -> Dict[str, Any]:
        clauses = [query]
        if min_year:
            clauses.append(f"yearPublished>={int(min_year)}")
        if max_year:
            clauses.append(f"yearPublished<={int(max_year)}")
        return {"q": " AND ".join(clauses), "limit": min(max(limit, 1), self.MAX_PER_REQUEST)}

    def _parse_response(self, response: requests.Response, query: str) -> List[Dict[str, Any]]:
        papers = []
        for item in response.json().get("results", []):
            title = (item.get("title") or "").strip()
            if not title:
                continue
            names = [a.get("name") for a in item.get("authors") or [] if isinstance(a, dict) and a.get("name")]
            doi = item.get("doi") or ""
            papers.append(self._paper(
                title=title,
                authors=", ".join(names) or "Unknown",
                year=item.get("yearPublished")
                or self._year_from_date(item.get("publishedDate") or item.get("depositedDate")),
                abstract=item.get("abstract") or "",
                url=item.get("downloadUrl") or (f"https://doi.org/{doi}" if doi else ""),
                citations=item.get("citationCount") or 0,
                doi=doi,
                core_id=item.get("id", ""),
            ))
        return papers
