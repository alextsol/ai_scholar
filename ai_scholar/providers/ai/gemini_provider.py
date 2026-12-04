import time
import requests
from typing import Optional, Dict, Any, List
from ...interfaces.ai_interface import IAIProvider
from ...config.providers_config import ProvidersConfig
from ...utils.ai_utils import parse_ai_response
from .ranking_mixin import AIRankingMixin

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GeminiProvider(AIRankingMixin, IAIProvider):
    """Google Gemini AI provider implementation (REST API, no SDK)"""

    def __init__(self, api_key: str, model_name: Optional[str] = None):
        self.api_key = api_key
        self.model_name = model_name or ProvidersConfig.AI.GEMINI_MODEL
        self.max_tokens = ProvidersConfig.AI.GOOGLE_MAX_TOKENS
        self.temperature = ProvidersConfig.AI.TEMPERATURE
        self.batch_size = ProvidersConfig.AI.GOOGLE_BATCH_SIZE
        self.quota_exceeded = False
        self.last_error_time = None

    def generate_content(self, prompt: str, operation_type: str = "general") -> Optional[str]:
        try:
            if operation_type == "ranking":
                temperature = 0.3
                top_p = 0.9
                max_tokens = min(4000, self.max_tokens)
            else:
                temperature = self.temperature
                top_p = ProvidersConfig.AI.TOP_P
                max_tokens = self.max_tokens

            response = requests.post(
                GEMINI_URL.format(model=self.model_name.removeprefix("models/")),
                headers={"x-goog-api-key": self.api_key},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": temperature,
                        "maxOutputTokens": max_tokens,
                        "topP": top_p,
                        "topK": ProvidersConfig.AI.TOP_K,
                    },
                },
                timeout=60,
            )
            response.raise_for_status()
            candidates = response.json().get("candidates") or []
            parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
            text = "".join(p.get("text", "") for p in parts).strip()

            if text:
                self.reset_quota_status()
                return text
            return None

        except Exception:
            # Any failure (bad key, retired model, quota) pauses this key so searches don't keep retrying it
            self.quota_exceeded = True
            self.last_error_time = time.time()
            raise

    def process_batch(self, prompt: str, batch_num: int, total_batches: int,
                      operation_type: str) -> Optional[List[Dict[str, Any]]]:
        response_text = self.generate_content(prompt, f"{operation_type} batch")
        if not response_text:
            return None
        return parse_ai_response(response_text)

    def get_provider_name(self) -> str:
        return "google_gemini"

    def is_available(self) -> bool:
        if self.quota_exceeded and self.last_error_time:
            cooldown_seconds = ProvidersConfig.AI.QUOTA_COOLDOWN_HOURS * 3600
            if time.time() - self.last_error_time > cooldown_seconds:
                self.reset_quota_status()
                return True
            return False
        return not self.quota_exceeded

    def get_optimal_batch_size(self, operation_type: str = "general") -> int:
        base_size = self.batch_size
        return base_size + 5 if operation_type == "description" else base_size

    def reset_quota_status(self):
        self.quota_exceeded = False
        self.last_error_time = None
