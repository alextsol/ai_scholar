from typing import Dict, List, Optional, Any
from ..interfaces.search_interface import ISearchProvider
from ..interfaces.ai_interface import IAIProvider
from ..interfaces.cache_interface import ICacheProvider
from ..interfaces.ranking_interface import IRankingProvider

# Search providers
from .arxiv_search_provider import ArxivSearchProvider
from .semantic_scholar_provider import SemanticScholarProvider
from .crossref_provider import CrossRefProvider
from .core_provider import COREProvider
from .openalex_provider import OpenAlexProvider

# AI providers
from .ai.gemini_provider import GeminiProvider
from .ai.openrouter_provider import OpenRouterProvider
from .ai.failover_provider import FailoverAIProvider
import logging

logger = logging.getLogger(__name__)

class ProviderRegistry:
    """Registry for managing all providers"""
    
    def __init__(self):
        self.search_providers: Dict[str, ISearchProvider] = {}
        self.ai_providers: Dict[str, IAIProvider] = {}
        self.failover_ai_provider: Optional[IAIProvider] = None
        self.cache_providers: Dict[str, ICacheProvider] = {}
        self.ranking_providers: Dict[str, IRankingProvider] = {}
        self._initialized = False
    
    def initialize_providers(self, config: Any):
        """Initialize all providers with configuration"""
        if self._initialized:
            return
        
        # Initialize search providers
        self._init_search_providers(config)
        
        # Initialize AI providers  
        self._init_ai_providers(config)
        
        # Initialize cache providers
        self._init_cache_providers(config)
        
        # Initialize ranking providers
        self._init_ranking_providers(config)
        
        self._initialized = True
    
    def _init_search_providers(self, config: Any):
        """Initialize search providers; credentials come from ProvidersConfig.Search (.env)"""
        from ..config.providers_config import ProvidersConfig
        search = ProvidersConfig.Search

        if not search.CONTACT_EMAIL:
            logger.warning("CONTACT_EMAIL is not set: CrossRef and OpenAlex will use their slower shared pools")

        self.search_providers['arxiv'] = ArxivSearchProvider()
        self.search_providers['semantic_scholar'] = SemanticScholarProvider(search.SEMANTIC_SCHOLAR_API_KEY)
        self.search_providers['crossref'] = CrossRefProvider(search.CROSSREF_API_KEY, search.CONTACT_EMAIL)
        self.search_providers['core'] = COREProvider(search.CORE_API_KEY)
        self.search_providers['openalex'] = OpenAlexProvider(search.CONTACT_EMAIL)
    
    def _init_ai_providers(self, config: Any):
        """Initialize AI providers; Gemini keys are tried first (fast), free OpenRouter models are the fallback"""
        from ..config import AIConfig

        gemini: List[IAIProvider] = []
        openrouter: List[IAIProvider] = []

        if AIConfig.OPENROUTER_API_KEY:
            for model in AIConfig.OPENROUTER_MODELS:
                provider = OpenRouterProvider(api_key=AIConfig.OPENROUTER_API_KEY, model_name=model)
                self.ai_providers[provider.get_provider_name()] = provider
                openrouter.append(provider)

        for i, api_key in enumerate(k for k in AIConfig.GOOGLE_API_KEYS if k):
            try:
                provider = GeminiProvider(api_key=api_key, model_name=AIConfig.GEMINI_MODEL)
            except Exception:
                logger.exception(f"Gemini key #{i + 1} could not be initialised")
                continue
            self.ai_providers[f'gemini_key_{i + 1}'] = provider
            gemini.append(provider)

        ordered = gemini + openrouter
        from ..config.providers_config import ProvidersConfig
        self.failover_ai_provider = FailoverAIProvider(ordered, ProvidersConfig.AI.AI_TOTAL_TIMEOUT_SECONDS) if ordered else None
    
    def _init_cache_providers(self, config: Any):
        """Initialize cache providers"""
        pass
    
    def _init_ranking_providers(self, config: Any):
        """Initialize ranking providers"""
        pass
    
    def get_search_provider(self, name: str) -> Optional[ISearchProvider]:
        """Get a search provider by name"""
        return self.search_providers.get(name)
    
    def get_ai_provider(self, name: str = None) -> Optional[IAIProvider]:
        """Get an AI provider by name or the first available one"""
        if name:
            return self.ai_providers.get(name)

        return self.failover_ai_provider
    
    def get_all_search_providers(self) -> Dict[str, ISearchProvider]:
        """Get all search providers"""
        return self.search_providers.copy()
    
    def get_all_ai_providers(self) -> Dict[str, IAIProvider]:
        """Get all AI providers"""
        return self.ai_providers.copy()
    
    def get_available_search_backends(self) -> List[str]:
        """Get list of available search backend names"""
        return [
            name for name, provider in self.search_providers.items()
            if provider.is_available()
        ]
    
    def get_available_ai_providers(self) -> List[str]:
        """Get list of available AI provider names"""
        return [
            name for name, provider in self.ai_providers.items()
            if provider.is_available()
        ]
    
    def is_initialized(self) -> bool:
        """Check if providers have been initialized"""
        return self._initialized

# Global provider registry
provider_registry = ProviderRegistry()
