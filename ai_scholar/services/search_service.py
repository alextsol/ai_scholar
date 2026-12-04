from typing import Any, Dict, List

from ..cache import get_cache_key, get_cached_result, cache_result, cleanup_expired_cache
from ..interfaces.search_interface import ISearchProvider
from ..models.paper import Paper
from ..models.search_request import SearchRequest
from ..models.search_result import SearchResult

import time


class SearchService:
    """Searches a single provider and returns the papers as a SearchResult."""

    def __init__(self, search_providers: Dict[str, ISearchProvider], default_backend: str = 'crossref'):
        self.search_providers = search_providers
        self.default_backend = default_backend

    def search_papers(self, search_request: SearchRequest) -> SearchResult:
        cleanup_expired_cache()

        backend = self._backend_for(search_request)
        if backend not in self.search_providers:
            raise ValueError(f"Unknown backend '{backend}' specified")

        cache_key = get_cache_key(
            search_request.query, search_request.limit, backend,
            search_request.min_year, search_request.max_year
        )

        cached = get_cached_result(cache_key)
        if cached is not None:
            return self._result(search_request, backend, cached, processing_time=0.0, cache_hit=True)

        started = time.time()
        # Providers handle their own retries and return [] when a source fails.
        papers = self.search_providers[backend].search(
            search_request.query, search_request.limit,
            search_request.min_year, search_request.max_year
        ) or []
        elapsed = time.time() - started

        if papers:
            cache_result(cache_key, papers)

        return self._result(search_request, backend, papers, processing_time=elapsed, cache_hit=False)

    def _backend_for(self, search_request: SearchRequest) -> str:
        """Only the first requested backend is used; multi-source search goes through PaperService."""
        return (search_request.backends or [self.default_backend])[0]

    @staticmethod
    def _result(search_request: SearchRequest, backend: str, papers: List[Dict[str, Any]],
                processing_time: float, cache_hit: bool) -> SearchResult:
        paper_objects = [Paper.from_dict(p) for p in papers if isinstance(p, dict)]
        return SearchResult(
            papers=paper_objects,
            query=search_request.query,
            total_found=len(paper_objects),
            processing_time=processing_time,
            ranking_mode=search_request.ranking_mode,
            backends_used=[backend],
            cache_hit=cache_hit
        )

    def get_available_backends(self) -> List[str]:
        return [name for name, provider in self.search_providers.items()
                if provider.is_available()]

    def validate_search_request(self, search_request: SearchRequest) -> bool:
        if not search_request.query or not search_request.query.strip():
            return False

        backend = self._backend_for(search_request)
        if backend not in self.search_providers:
            return False

        return self.search_providers[backend].validate_query(search_request.query)

    def get_provider_info(self, backend: str) -> Dict[str, Any]:
        if backend not in self.search_providers:
            return {}

        provider = self.search_providers[backend]
        return {
            'name': provider.get_provider_name(),
            'available': provider.is_available(),
            'backend_key': backend
        }
