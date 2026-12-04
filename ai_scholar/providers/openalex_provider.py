from typing import Any, Dict, List, Optional

import requests

from .http_base import HttpSearchProvider

MAX_ABSTRACT_CHARS = 1000
MAX_PER_PAGE = 200


class OpenAlexProvider(HttpSearchProvider):
    """OpenAlex works API. Passing a contact email puts requests in the faster 'polite pool'."""

    NAME = "OpenAlex"
    SOURCE = "openalex"
    URL = "https://api.openalex.org/works"

    def __init__(self, mailto: Optional[str] = None):
        super().__init__(mailto=mailto)

    def _build_params(self, query: str, limit: int, min_year: Optional[int],
                      max_year: Optional[int]) -> Dict[str, Any]:
        params: Dict[str, Any] = {
            "search": query.replace('"', ""),
            "per-page": min(limit * 3, MAX_PER_PAGE),
            "sort": "relevance_score:desc",
        }
        filters = []
        if min_year:
            filters.append(f"from_publication_date:{min_year}-01-01")
        if max_year:
            filters.append(f"to_publication_date:{max_year}-12-31")
        if filters:
            params["filter"] = ",".join(filters)
        if self.mailto:
            params["mailto"] = self.mailto
        return params

    def _parse_response(self, response: requests.Response, query: str) -> List[Dict[str, Any]]:
        papers = [self._standardize(item) for item in response.json().get("results", [])]
        papers = [p for p in papers if p]
        return self._filter_and_sort(papers, query.lower().split())

    def _standardize(self, item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        title = item.get("display_name")
        if not title or title.lower() == "unknown":
            return None

        names = [a.get("author", {}).get("display_name") for a in item.get("authorships") or []]
        doi = item.get("doi") or ""
        source = (item.get("primary_location") or {}).get("source") or {}
        open_access = item.get("open_access") or {}

        return self._paper(
            title=title,
            authors=", ".join(n for n in names if n) or "Unknown",
            year=item.get("publication_year") or self._year_from_date(item.get("publication_date")),
            abstract=self._abstract(item.get("abstract_inverted_index")),
            url=doi or item.get("id", ""),
            citations=item.get("cited_by_count") or 0,
            venue=source.get("display_name", ""),
            doi=doi,
            publication_type=item.get("type", ""),
            openalex_id=item.get("id", ""),
            is_oa=open_access.get("is_oa", False),
            oa_url=open_access.get("oa_url", ""),
            published_date=item.get("publication_date", ""),
        )

    @staticmethod
    def _abstract(inverted_index: Optional[Dict[str, List[int]]]) -> str:
        """OpenAlex stores abstracts as {word: [positions]}; rebuild the text."""
        if not inverted_index:
            return ""
        placed = sorted((pos, word) for word, positions in inverted_index.items() for pos in positions)
        text = " ".join(word for _, word in placed)
        return text[:MAX_ABSTRACT_CHARS] + "..." if len(text) > MAX_ABSTRACT_CHARS else text

    def _filter_and_sort(self, papers: List[Dict[str, Any]], query_words: List[str]) -> List[Dict[str, Any]]:
        """Drop weak/irrelevant papers and sort the rest by a relevance + quality score."""
        words = [w for w in query_words if len(w) > 2]
        scored = []
        for paper in papers:
            if len(paper["title"].strip()) < 10 or paper["authors"] == "Unknown":
                continue
            if not paper["url"] and not paper["doi"]:
                continue

            relevance = self._relevance(paper, words)
            if len(query_words) == 1 and len(query_words[0]) <= 4 and relevance < 3:
                continue
            if len(query_words) <= 2 and relevance < 2:
                continue
            scored.append((relevance + self._quality(paper), paper))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [paper for _, paper in scored]

    @staticmethod
    def _relevance(paper: Dict[str, Any], words: List[str]) -> int:
        title = f" {paper['title'].lower()} "
        abstract = f" {paper['abstract'].lower()} " if paper["abstract"] else ""
        score = 0
        for word in words:
            if f" {word} " in title:
                score += 5
            elif word in title:
                score += 3
            if abstract and f" {word} " in abstract:
                score += 2
            elif abstract and word in abstract:
                score += 1
        if len(words) > 1 and all(w in title or w in abstract for w in words):
            score += 3
        return score

    @staticmethod
    def _quality(paper: Dict[str, Any]) -> int:
        score = 2 if paper["doi"] else 0
        if len(paper["abstract"].strip()) > 30:
            score += 2
        citations = paper["citations"] if isinstance(paper["citations"], int) else 0
        score += 3 if citations >= 100 else 2 if citations >= 50 else 1 if citations >= 10 else 0
        if isinstance(paper["year"], int) and paper["year"] >= 2014:
            score += 1
        if paper.get("is_oa"):
            score += 1
        return score
