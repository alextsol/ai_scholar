import logging
import time
from typing import Any, Dict, List, Optional

from ..enums.search_modes import RankingMode
from ..interfaces.ai_interface import IAIProvider
from .paper_ranking_service import PaperRankingService

logger = logging.getLogger(__name__)


class AIService:
    """Ranks a list of papers in the requested mode; AI ranking falls back to citations on failure."""

    DEFAULT_LIMIT = 10

    def __init__(self, ai_provider: Optional[IAIProvider]):
        self.ai_provider = ai_provider

    def rank_papers(self, query: str, papers: List[Dict[str, Any]],
                    ranking_mode: str = RankingMode.AI.value, limit: int = DEFAULT_LIMIT,
                    stats: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        if ranking_mode != RankingMode.AI.value:
            return PaperRankingService.rank_without_ai(papers, ranking_mode, limit)

        stats = stats if stats is not None else {}
        if not self.ai_provider:
            stats['ai_fallback'] = True
            return PaperRankingService.rank_by_citations(papers, limit)

        started = time.time()
        try:
            ranked = self.ai_provider.rank_papers(query, papers, limit)
            stats['ai_processing_time'] = time.time() - started
            return ranked
        except Exception as e:
            logger.warning("AI ranking failed, falling back to citations: %s", e)
            stats['ai_fallback'] = True
            return PaperRankingService.rank_by_citations(papers, limit)
