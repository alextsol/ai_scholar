import json
import logging
import re
from typing import Any, Dict, List

from .prompts import RANKING_PROMPT_TEMPLATE

logger = logging.getLogger(__name__)

MAX_PAPERS_IN_PROMPT = 50
MAX_ABSTRACT_CHARS = 400
TITLE_MATCH_THRESHOLD = 0.7
STOP_WORDS = {'a', 'an', 'the', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by'}


class AIRankingMixin:
    """Prompt-based paper ranking shared by every AI provider.

    Hosts must implement generate_content(prompt, operation_type).
    """

    def rank_papers(self, query: str, papers: List[Dict[str, Any]], limit: int = 10) -> List[Dict[str, Any]]:
        if not papers:
            return []

        prompt = self._build_ranking_prompt(query, papers, limit)
        response = self.generate_content(prompt, "ranking")
        if not response:
            raise RuntimeError(f"{self.get_provider_name()} returned an empty ranking response")

        ranked = self._parse_ranking_response(response, papers, limit)
        if not ranked:
            raise RuntimeError(f"{self.get_provider_name()} returned an unparseable ranking response")
        return ranked

    def _build_ranking_prompt(self, query: str, papers: List[Dict[str, Any]], limit: int) -> str:
        papers_text = ""
        for i, paper in enumerate(papers[:MAX_PAPERS_IN_PROMPT]):
            abstract = (paper.get('abstract') or 'N/A')[:MAX_ABSTRACT_CHARS]
            papers_text += (
                f"\nPaper {i + 1}:\n"
                f"Title: {paper.get('title', 'N/A')}\n"
                f"Authors: {paper.get('authors', 'N/A')}\n"
                f"Year: {paper.get('year', 'N/A')}\n"
                f"Citations: {paper.get('citations', 'N/A')}\n"
                f"Source: {paper.get('source', 'N/A')}\n"
                f"Abstract: {abstract}\n---\n"
            )
        return RANKING_PROMPT_TEMPLATE.format(query=query, papers_text=papers_text, limit=limit)

    def _parse_ranking_response(self, response: str, papers: List[Dict[str, Any]],
                                limit: int) -> List[Dict[str, Any]]:
        """Match the model's JSON ranking back onto the original papers; [] if unusable."""
        match = re.search(r'\[.*\]', response, re.DOTALL)
        if not match:
            return []
        try:
            ranking_data = json.loads(match.group())
        except json.JSONDecodeError:
            return []

        ranked: List[Dict[str, Any]] = []
        used_titles = set()
        for info in ranking_data[:limit]:
            if not isinstance(info, dict):
                continue
            best, best_score = None, 0.0
            for paper in papers:
                title = paper.get('title', '')
                if title in used_titles:
                    continue
                score = self._title_similarity(title, info.get('title', ''))
                if score > best_score and score > TITLE_MATCH_THRESHOLD:
                    best, best_score = paper, score
            if best:
                item = best.copy()
                item['explanation'] = info.get('explanation', '')
                item['ai_relevance_score'] = info.get('relevance_score', 0)
                item['ranking_confidence'] = best_score
                ranked.append(item)
                used_titles.add(best.get('title', ''))

        return ranked if len(ranked) >= min(3, limit) else []

    @staticmethod
    def _title_similarity(title1: str, title2: str) -> float:
        if not title1 or not title2:
            return 0.0
        a, b = title1.lower().strip(), title2.lower().strip()
        if a == b:
            return 1.0
        if a in b or b in a:
            return 0.9
        words_a, words_b = set(a.split()) - STOP_WORDS, set(b.split()) - STOP_WORDS
        if not words_a or not words_b:
            return 0.0
        return len(words_a & words_b) / len(words_a | words_b)
