from typing import Any, Dict, List, Optional

import requests

from ..enums.providers import ProviderType
from .http_base import HttpSearchProvider


class SemanticScholarProvider(HttpSearchProvider):
    """Semantic Scholar Graph API. With an API key the limit is 1 request/second."""

    NAME = ProviderType.SEMANTIC_SCHOLAR.value
    SOURCE = ProviderType.SEMANTIC_SCHOLAR.value
    URL = "https://api.semanticscholar.org/graph/v1/paper/search"
    MIN_INTERVAL = 1.2
    API_LIMIT = 100
    FIELDS = "paperId,title,authors,year,abstract,citationCount,url,venue,publicationDate"

    def __init__(self, api_key: Optional[str] = None):
        super().__init__(api_key=api_key)

    def _headers(self) -> Dict[str, str]:
        headers = super()._headers()
        if self.api_key:
            headers["x-api-key"] = self.api_key
        return headers

    def _build_params(self, query: str, limit: int, min_year: Optional[int],
                      max_year: Optional[int]) -> Dict[str, Any]:
        params: Dict[str, Any] = {"query": query, "limit": min(limit, self.API_LIMIT), "fields": self.FIELDS}
        if min_year or max_year:
            params["year"] = f"{min_year or ''}-{max_year or ''}"
        return params

    def _parse_response(self, response: requests.Response, query: str) -> List[Dict[str, Any]]:
        papers = []
        for item in response.json().get("data", []):
            names = [a.get("name") for a in item.get("authors") or [] if a.get("name")]
            paper_id = item.get("paperId", "")
            year = item.get("year") or self._year_from_date(item.get("publicationDate"))
            citations = item.get("citationCount")
            papers.append(self._paper(
                title=item.get("title") or "No title",
                authors=", ".join(names) or "Unknown",
                year=year,
                abstract=item.get("abstract") or "",
                url=item.get("url") or (f"https://www.semanticscholar.org/paper/{paper_id}" if paper_id else ""),
                citations="N/A" if citations is None else citations,
                venue=item.get("venue", ""),
                paper_id=paper_id,
                publication_date=item.get("publicationDate", ""),
            ))
        return papers
