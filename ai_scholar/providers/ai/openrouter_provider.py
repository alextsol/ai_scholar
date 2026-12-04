import logging
import time
import requests
from typing import Optional, Dict, Any, List
from ...interfaces.ai_interface import IAIProvider
from ...config.providers_config import ProvidersConfig
from ...utils.ai_utils import parse_ai_response
from .ranking_mixin import AIRankingMixin

logger = logging.getLogger(__name__)

API_URL = "https://openrouter.ai/api/v1/chat/completions"
REQUEST_TIMEOUT = (10, 30)  # (connect, read) seconds; free models can hang


class OpenRouterProvider(AIRankingMixin, IAIProvider):
    """OpenRouter provider; works with any model id, including the free ':free' models."""

    def __init__(self, api_key: str, model_name: Optional[str] = None):
        self.api_key = api_key
        self.model_name = model_name or ProvidersConfig.AI.OPENROUTER_MODEL
        self.max_tokens = ProvidersConfig.AI.OPENROUTER_MAX_TOKENS
        self.temperature = ProvidersConfig.AI.TEMPERATURE
        self.batch_size = ProvidersConfig.AI.OPENROUTER_BATCH_SIZE
        self.quota_exceeded = False
        self.last_error_time = None

    def generate_content(self, prompt: str, operation_type: str = "general") -> Optional[str]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://ai-scholar.local",
            "X-Title": "AI Scholar Research Tool"
        }
        data = {
            "model": self.model_name,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens
        }

        try:
            response = requests.post(API_URL, headers=headers, json=data, timeout=REQUEST_TIMEOUT)
        except requests.exceptions.RequestException:
            self._start_cooldown()
            raise

        if response.status_code == 429:
            self._start_cooldown()
            raise RuntimeError(f"OpenRouter rate limit exceeded for {self.model_name}")
        if response.status_code != 200:
            self._start_cooldown()
            raise RuntimeError(f"OpenRouter HTTP {response.status_code} for {self.model_name}: {response.text[:200]}")

        choices = response.json().get("choices") or []
        content = (choices[0].get("message", {}).get("content") or "").strip() if choices else ""
        if content:
            self.reset_quota_status()
        return content or None

    def process_batch(self, prompt: str, batch_num: int, total_batches: int,
                      operation_type: str) -> Optional[List[Dict[str, Any]]]:
        response_text = self.generate_content(prompt, f"{operation_type} batch")
        if not response_text:
            return None
        return parse_ai_response(response_text)

    def get_provider_name(self) -> str:
        return f"openrouter:{self.model_name}"

    def is_available(self) -> bool:
        if self.quota_exceeded and self.last_error_time:
            cooldown_seconds = ProvidersConfig.AI.OPENROUTER_COOLDOWN_SECONDS
            if time.time() - self.last_error_time > cooldown_seconds:
                self.reset_quota_status()
                return True
            return False
        return not self.quota_exceeded

    def get_optimal_batch_size(self, operation_type: str = "general") -> int:
        base_size = self.batch_size
        return base_size + 5 if operation_type == "description" else base_size

    def _start_cooldown(self):
        self.quota_exceeded = True
        self.last_error_time = time.time()

    def reset_quota_status(self):
        self.quota_exceeded = False
        self.last_error_time = None
