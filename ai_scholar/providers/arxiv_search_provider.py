from typing import Any, Dict, List, Optional
import xml.etree.ElementTree as ET

import requests

from .http_base import HttpSearchProvider

ATOM = "http://www.w3.org/2005/Atom"


class ArxivSearchProvider(HttpSearchProvider):
    """arXiv Atom API (no key, no citation counts)."""

    NAME = "arXiv"
    SOURCE = "arxiv"
    URL = "https://export.arxiv.org/api/query"
    MIN_INTERVAL = 3.0  # arXiv asks for at most one request every 3 seconds
    MAX_PER_REQUEST = 100

    def __init__(self):
        super().__init__()

    def _headers(self) -> Dict[str, str]:
        return {"User-Agent": "AI-Scholar/1.0"}

    def _build_params(self, query: str, limit: int, min_year: Optional[int],
                      max_year: Optional[int]) -> Dict[str, Any]:
        search_query = f'all:"{query}"'
        if min_year or max_year:
            start = f"{min_year}0101" if min_year else "*"
            end = f"{max_year}1231" if max_year else "*"
            search_query += f" AND submittedDate:[{start} TO {end}]"
        return {
            "search_query": search_query,
            "start": 0,
            "max_results": min(limit, self.MAX_PER_REQUEST),
            "sortBy": "relevance",
            "sortOrder": "descending",
        }

    def _parse_response(self, response: requests.Response, query: str) -> List[Dict[str, Any]]:
        root = ET.fromstring(response.text)
        papers = []
        for entry in root.findall(f"{{{ATOM}}}entry"):
            title = self._text(entry, "title")
            if not title:
                continue
            url = self._text(entry, "id")
            authors = [n for n in (self._text(a, "name") for a in entry.findall(f"{{{ATOM}}}author")) if n]
            papers.append(self._paper(
                title=title,
                authors=", ".join(authors) or "Unknown",
                year=self._year_from_date(self._text(entry, "published")),
                abstract=self._text(entry, "summary"),
                url=url,
                citations="N/A",  # arXiv has no citation counts
                categories=[c.get("term") for c in entry.findall(f"{{{ATOM}}}category") if c.get("term")],
                arxiv_id=url.rsplit("/", 1)[-1] if "arxiv.org/abs/" in url else "",
            ))
        return papers

    @staticmethod
    def _text(element: ET.Element, tag: str) -> str:
        child = element.find(f"{{{ATOM}}}{tag}")
        return " ".join(child.text.split()) if child is not None and child.text else ""
