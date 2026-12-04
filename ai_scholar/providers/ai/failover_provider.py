import logging
import time
from typing import Any, Dict, List, Optional

from ...interfaces.ai_interface import IAIProvider


logger = logging.getLogger(__name__)


class FailoverAIProvider(IAIProvider):
    """Tries each wrapped provider in order, skipping ones that are unavailable or failing."""

    def __init__(self, providers: List[IAIProvider], total_timeout: float = 60):
        if not providers:
            raise ValueError("FailoverAIProvider needs at least one provider")
        self.providers = providers
        self.total_timeout = total_timeout

    def _first_success(self, method: str, *args, **kwargs):
        last_error: Optional[Exception] = None
        deadline = time.monotonic() + self.total_timeout
        for provider in self.providers:
            if time.monotonic() > deadline:
                logger.warning(f"AI failover time budget exhausted before {provider.get_provider_name()}")
                break
            if not provider.is_available():
                continue
            try:
                result = getattr(provider, method)(*args, **kwargs)
                if result:
                    return result
            except Exception as e:
                last_error = e
                logger.warning(f"{provider.get_provider_name()} failed ({method}): {e}")
        raise RuntimeError(f"All AI providers failed for {method}") from last_error

    def rank_papers(self, query: str, papers: List[Dict[str, Any]], limit: int = 10) -> List[Dict[str, Any]]:
        if not papers:
            return []
        return self._first_success("rank_papers", query, papers, limit)

    def generate_content(self, prompt: str, operation_type: str = "general") -> Optional[str]:
        return self._first_success("generate_content", prompt, operation_type)

    def process_batch(self, prompt: str, batch_num: int, total_batches: int,
                      operation_type: str) -> Optional[List[Dict[str, Any]]]:
        return self._first_success("process_batch", prompt, batch_num, total_batches, operation_type)

    def get_provider_name(self) -> str:
        return "failover(" + ",".join(p.get_provider_name() for p in self.providers) + ")"

    def is_available(self) -> bool:
        return any(p.is_available() for p in self.providers)

    def get_optimal_batch_size(self, operation_type: str = "general") -> int:
        return min(p.get_optimal_batch_size(operation_type) for p in self.providers)
