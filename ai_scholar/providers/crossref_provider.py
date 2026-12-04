import re
from datetime import datetime
from typing import Any, Dict, List, Optional

import requests

from .http_base import HttpSearchProvider

GENERIC_TITLES = (
    "machine learning", "artificial intelligence", "deep learning", "neural networks",
    "data mining", "introduction to", "overview of", "survey of", "review of",
)


class CrossRefProvider(HttpSearchProvider):
    """CrossRef works API. Sorted by citation count, recent journal articles only."""

    NAME = "CrossRef"
    SOURCE = "crossref"
    URL = "https://api.crossref.org/works"
    MIN_QUERY_LENGTH = 2
    MAX_ROWS = 500
    DEFAULT_WINDOW_YEARS = 20

    def __init__(self, api_key: Optional[str] = None, mailto: Optional[str] = None):
        super().__init__(api_key=api_key, mailto=mailto)

    def _headers(self) -> Dict[str, str]:
        headers = super()._headers()
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _build_params(self, query: str, limit: int, min_year: Optional[int],
                      max_year: Optional[int]) -> Dict[str, Any]:
        filters = ["type:journal-article"]
        if min_year:
            filters.append(f"from-pub-date:{min_year}")
        if max_year:
            filters.append(f"until-pub-date:{max_year}")
        else:
            filters.append(f"from-pub-date:{datetime.now().year - self.DEFAULT_WINDOW_YEARS}")
        return {
            "query": query,
            "rows": min(limit * 2, self.MAX_ROWS),
            "sort": "is-referenced-by-count",
            "order": "desc",
            "filter": ",".join(filters),
        }

    def _parse_response(self, response: requests.Response, query: str) -> List[Dict[str, Any]]:
        papers = [self._standardize(item) for item in response.json().get("message", {}).get("items", [])]
        return [p for p in papers if p and not self._is_generic_title(p["title"])
                and p["authors"] != "Unknown"]

    def _standardize(self, item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        titles = item.get("title") or []
        if not titles:
            return None

        names = []
        for author in item.get("author") or []:
            given, family = author.get("given", ""), author.get("family", "")
            name = f"{given} {family}".strip() if family else ""
            if name:
                names.append(name)

        date = item.get("published-print") or item.get("published-online") or {}
        try:
            year = date["date-parts"][0][0] or "Unknown"
        except (KeyError, IndexError, TypeError):
            year = "Unknown"

        doi = item.get("DOI", "")
        try:
            citations = int(item.get("is-referenced-by-count") or 0)
        except (TypeError, ValueError):
            citations = 0
        container = item.get("container-title") or []

        return self._paper(
            title=titles[0],
            authors=", ".join(names) or "Unknown",
            year=year,
            abstract=self._clean_abstract(item.get("abstract", "")),
            url=f"https://doi.org/{doi}" if doi else item.get("URL", ""),
            citations=citations,
            venue=container[0] if container else "",
            doi=doi,
            publisher=item.get("publisher", ""),
            type=item.get("type", ""),
        )

    @staticmethod
    def _clean_abstract(abstract: str) -> str:
        text = re.sub(r"<[^<]+?>", "", abstract or "").replace("&nbsp;", " ").replace("&amp;", "&")
        return " ".join(text.split())

    @staticmethod
    def _is_generic_title(title: str) -> bool:
        """Skip one-line topic titles such as 'Deep learning' or 'Introduction to'."""
        clean = title.strip().lower()
        if clean in GENERIC_TITLES:
            return True
        if len(clean.split()) <= 3:
            return any(p in clean and len(clean.replace(p, "").strip()) < 5 for p in GENERIC_TITLES)
        return False
