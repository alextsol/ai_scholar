from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional, Dict, Any, Tuple
from ..interfaces.ai_interface import IAIProvider
from ..interfaces.ranking_interface import IRankingProvider
from ..models.paper import Paper
from ..models.search_result import SearchResult
from ..config.settings import Settings
from ..enums.providers import ProviderType
from ..enums.search_modes import RankingMode
from .paper_ranking_service import PaperRankingService
from ..utils.paper_processing_utils import PaperProcessingUtils
from ..utils.ttl_cache import TTLCache
import time
import logging

logger = logging.getLogger(__name__)

CITATION_PROVIDERS = (
    ProviderType.SEMANTIC_SCHOLAR.value, ProviderType.CROSSREF.value,
    ProviderType.OPENALEX.value, ProviderType.CORE.value,
)

# Multipliers applied to the base per-provider limit, per ranking mode
CITATION_MULTIPLIERS = {
    ProviderType.SEMANTIC_SCHOLAR.value: 2,
    ProviderType.CROSSREF.value: 1.5,
    ProviderType.OPENALEX.value: 1.5,
}
YEAR_MULTIPLIERS = {
    ProviderType.ARXIV.value: 2,
    ProviderType.SEMANTIC_SCHOLAR.value: 1.8,
    ProviderType.OPENALEX.value: 1.5,
    ProviderType.CROSSREF.value: 1.3,
}


class PaperService:

    def __init__(self, search_providers: Dict[str, Any], ai_provider: Optional[IAIProvider],
                 ranking_provider: Optional[IRankingProvider]):
        self.search_providers = search_providers
        self.ai_provider = ai_provider
        self.ranking_provider = ranking_provider
        self.cache = TTLCache(Settings.SEARCH_CACHE_TTL_SECONDS)

    def aggregate_and_rank_papers(self, query: str, limit: int, ai_result_limit: int,
                                  ranking_mode: str, min_year: Optional[int] = None,
                                  max_year: Optional[int] = None) -> SearchResult:
        cache_key = (query.strip().lower(), limit, ai_result_limit, ranking_mode, min_year, max_year,
                     tuple(sorted(self.search_providers)))
        cached = self.cache.get(cache_key)
        if cached is not None:
            logger.info(f"Cache hit for '{query}' ({ranking_mode})")
            return cached

        result = self._aggregate_and_rank(query, limit, ai_result_limit, ranking_mode, min_year, max_year)
        stats = result.aggregation_stats or {}
        # Don't cache empty results or AI fallbacks, so the next try can do better
        if result.papers and not stats.get('ai_fallback'):
            self.cache.set(cache_key, result)
        return result

    def _aggregate_and_rank(self, query: str, limit: int, ai_result_limit: int,
                            ranking_mode: str, min_year: Optional[int] = None,
                            max_year: Optional[int] = None) -> SearchResult:
        start_time = time.time()

        stats = {
            'total_collected': 0,
            'after_pre_filter': 0,
            'after_dedup': 0,
            'sent_to_ai': 0,
            'providers_used': {},
            'pre_ranking_applied': False
        }

        providers_to_use, per_provider_limits = self._optimize_provider_usage(
            ranking_mode, limit, ai_result_limit
        )

        aggregated_papers, sources_used = self._collect_papers(
            query, limit, min_year, max_year, providers_to_use, per_provider_limits, stats
        )

        if not aggregated_papers:
            return SearchResult(
                papers=[],
                query=query,
                total_found=0,
                processing_time=time.time() - start_time,
                ranking_mode=ranking_mode,
                backends_used=sources_used,
                aggregation_stats=stats
            )

        stats['after_pre_filter'] = len(aggregated_papers)

        if min_year is not None or max_year is not None:
            aggregated_papers = PaperProcessingUtils.filter_papers_by_year(
                aggregated_papers, min_year, max_year
            )

        unique_papers = PaperProcessingUtils.remove_duplicates(aggregated_papers)
        stats['after_dedup'] = len(unique_papers)

        max_papers_for_ai = Settings.MAX_PAPERS_FOR_AI
        if len(unique_papers) > max_papers_for_ai:
            pre_ranked = PaperProcessingUtils.fast_pre_rank(unique_papers, query, max_papers_for_ai)
            stats['pre_ranking_applied'] = True
        else:
            pre_ranked = unique_papers
        stats['sent_to_ai'] = len(pre_ranked)

        ranked_papers = self._rank(pre_ranked, query, ai_result_limit, ranking_mode, stats)

        PaperProcessingUtils.cleanup_temporary_fields(ranked_papers)
        final_papers = PaperProcessingUtils.merge_ranked_with_details(ranked_papers, aggregated_papers)

        paper_objects = [
            Paper(
                title=p.get('title', ''),
                authors=p.get('authors', ''),
                abstract=p.get('abstract', ''),
                year=p.get('year'),
                url=p.get('url', ''),
                citations=p.get('citations', 0),
                source=p.get('source', ''),
                published=p.get('published', ''),
                explanation=p.get('explanation', '')
            )
            for p in final_papers[:ai_result_limit]
        ]

        return SearchResult(
            papers=paper_objects,
            query=query,
            total_found=len(final_papers),
            processing_time=time.time() - start_time,
            ranking_mode=ranking_mode,
            backends_used=sources_used,
            aggregation_stats=stats
        )

    def _collect_papers(self, query: str, limit: int, min_year: Optional[int],
                        max_year: Optional[int], providers_to_use: List[str],
                        per_provider_limits: Dict[str, int],
                        stats: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[str]]:
        """Query all selected providers in parallel and pre-filter their results."""
        selected = [(name, fn) for name, fn in self.search_providers.items() if name in providers_to_use]
        if not selected:
            return [], []

        def fetch(item):
            name, search_func = item
            provider_limit = per_provider_limits.get(name, limit)
            logger.info(f"Calling {name} with limit {provider_limit}")
            try:
                result = search_func(query, provider_limit, min_year, max_year)
                return name, PaperProcessingUtils.extract_papers_from_result(result, name)
            except Exception as e:
                logger.error(f"Error calling {name}: {e}")
                return name, []

        with ThreadPoolExecutor(max_workers=len(selected)) as pool:
            results = list(pool.map(fetch, selected))

        aggregated: List[Dict[str, Any]] = []
        sources_used: List[str] = []
        for name, papers in results:
            logger.info(f"{name} returned {len(papers)} papers")
            if not papers:
                stats['providers_used'][name] = {'raw_count': 0, 'after_filter': 0}
                continue

            stats['total_collected'] += len(papers)
            try:
                kept = PaperProcessingUtils.pre_filter_papers(papers, query, name)
            except Exception as e:
                logger.error(f"Error filtering {name} papers: {e}")
                kept = papers
            stats['providers_used'][name] = {'raw_count': len(papers), 'after_filter': len(kept)}
            aggregated.extend(kept)
            sources_used.append(name)

        return aggregated, sources_used

    def _rank(self, papers: List[Dict[str, Any]], query: str, limit: int,
              ranking_mode: str, stats: Dict[str, Any]) -> List[Dict[str, Any]]:
        if ranking_mode == RankingMode.AI.value and self.ai_provider:
            try:
                ai_start = time.time()
                ranked = self.ai_provider.rank_papers(query, papers, limit)
                stats['ai_processing_time'] = time.time() - ai_start
                return ranked
            except Exception as e:
                logger.warning(f"AI ranking failed, falling back to citations: {e}")
                stats['ai_fallback'] = True
                return PaperRankingService.rank_by_citations(papers, limit)
        if ranking_mode == RankingMode.CITATIONS.value:
            return PaperRankingService.rank_by_citations(papers, limit)
        if ranking_mode == RankingMode.YEAR.value:
            return PaperRankingService.rank_by_year(papers, limit)
        return papers[:limit]

    def _optimize_provider_usage(self, ranking_mode: str, limit: int,
                                 ai_result_limit: int) -> Tuple[List[str], Dict[str, int]]:
        all_providers = list(self.search_providers.keys())
        max_per = Settings.MAX_PER_PROVIDER

        if ranking_mode == RankingMode.CITATIONS.value:
            providers_to_use = [p for p in all_providers if p in CITATION_PROVIDERS]
            target_total, multipliers = max(ai_result_limit * 10, 500), CITATION_MULTIPLIERS
        elif ranking_mode == RankingMode.YEAR.value:
            providers_to_use = all_providers
            target_total, multipliers = max(ai_result_limit * 8, 400), YEAR_MULTIPLIERS
        else:
            uniform = min(limit, max_per)
            return all_providers, {p: uniform for p in all_providers}

        if not providers_to_use:
            return [], {}

        base = min(target_total // len(providers_to_use), max_per)
        limits = {p: int(min(base * multipliers.get(p, 1), max_per)) for p in providers_to_use}
        logger.info(f"{ranking_mode} mode: {len(providers_to_use)} providers, limits {limits}")
        return providers_to_use, limits

    def compare_papers(self, papers: List[Dict[str, Any]],
                       criteria: List[str]) -> Dict[str, Any]:
        """Compare multiple papers based on specified criteria"""
        comparers = {
            'citations': self._compare_by_citations,
            'year': self._compare_by_year,
            'relevance': self._compare_by_relevance,
        }
        return {
            'papers': papers,
            'criteria': criteria,
            'comparison_matrix': {c: comparers[c](papers) for c in criteria if c in comparers},
            'summary': {}
        }

    def _compare_by_citations(self, papers: List[Dict[str, Any]]) -> Dict[str, Any]:
        citation_data = []
        for i, paper in enumerate(papers):
            citations = paper.get('citations') or paper.get('citation') or 0
            try:
                citation_count = int(citations) if citations != 'N/A' else 0
            except (ValueError, TypeError):
                citation_count = 0
            citation_data.append({'index': i, 'citations': citation_count})

        citation_data.sort(key=lambda x: x['citations'], reverse=True)
        return {
            'ranking': citation_data,
            'highest': citation_data[0] if citation_data else None,
            'average': sum(x['citations'] for x in citation_data) / len(citation_data) if citation_data else 0
        }

    def _compare_by_year(self, papers: List[Dict[str, Any]]) -> Dict[str, Any]:
        year_data = []
        for i, paper in enumerate(papers):
            year = paper.get('year', 0)
            try:
                year_val = int(year) if year != 'Unknown year' else 0
            except (ValueError, TypeError):
                year_val = 0
            year_data.append({'index': i, 'year': year_val})

        year_data.sort(key=lambda x: x['year'], reverse=True)
        return {
            'ranking': year_data,
            'newest': year_data[0] if year_data else None,
            'oldest': year_data[-1] if year_data else None,
            'average': sum(x['year'] for x in year_data) / len(year_data) if year_data else 0
        }

    def _compare_by_relevance(self, papers: List[Dict[str, Any]]) -> Dict[str, Any]:
        relevance_data = []
        for i, paper in enumerate(papers):
            relevance_score = len(paper.get('title', '')) / 100.0
            relevance_data.append({'index': i, 'relevance': relevance_score})

        relevance_data.sort(key=lambda x: x['relevance'], reverse=True)
        return {
            'ranking': relevance_data,
            'most_relevant': relevance_data[0] if relevance_data else None,
            'average': sum(x['relevance'] for x in relevance_data) / len(relevance_data) if relevance_data else 0
        }
