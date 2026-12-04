import time
import google.generativeai as genai
from typing import Optional, Dict, Any, List
from ...interfaces.ai_interface import IAIProvider
from ...config.providers_config import ProvidersConfig
from ...utils.ai_utils import parse_ai_response
from .ranking_mixin import AIRankingMixin


class GeminiProvider(AIRankingMixin, IAIProvider):
    """Google Gemini AI provider implementation"""

    def __init__(self, api_key: str, model_name: Optional[str] = None):
        self.api_key = api_key
        self.model_name = model_name or ProvidersConfig.AI.GEMINI_MODEL
        self.max_tokens = ProvidersConfig.AI.GOOGLE_MAX_TOKENS
        self.temperature = ProvidersConfig.AI.TEMPERATURE
        self.batch_size = ProvidersConfig.AI.GOOGLE_BATCH_SIZE
        self.quota_exceeded = False
        self.last_error_time = None

        genai.configure(api_key=self.api_key)
        self.model = genai.GenerativeModel(self.model_name)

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

            # configure() is process-global, so re-select this provider's key before each call
            genai.configure(api_key=self.api_key)
            response = self.model.generate_content(
                prompt,
                generation_config=genai.types.GenerationConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens,
                    top_p=top_p,
                    top_k=ProvidersConfig.AI.TOP_K
                )
            )

            if response and hasattr(response, 'text') and response.text:
                self.reset_quota_status()
                return response.text.strip()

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
