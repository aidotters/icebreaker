from src.api.v1.config import settings
from src.api.v1.domain.gateways.llm_gateway import LlmGateway
from src.api.v1.domain.gateways.source_gateway import SourceGateway


def get_longterm_memory_client() -> SourceGateway:
    if settings.use_mock_longterm_memory:
        from src.api.v1.infra.longterm_memory.longterm_memory_client_mock import LongtermMemoryClientMock

        return LongtermMemoryClientMock()
    else:
        from src.api.v1.infra.longterm_memory.longterm_memory_client_impl import LongtermMemoryClientImpl

        return LongtermMemoryClientImpl()


def get_llm_client() -> LlmGateway:
    if settings.llm_provider == "gemini":
        from src.api.v1.infra.llm.llm_client_gemini import LlmClientGemini

        return LlmClientGemini()
    else:
        from src.api.v1.infra.llm.llm_client_ollama import LlmClientOllama

        return LlmClientOllama()


def get_user_attributes_client() -> SourceGateway:
    if settings.use_mock_user_attributes:
        from src.api.v1.infra.user_attributes.user_attributes_client_mock import UserAttributesClientMock

        return UserAttributesClientMock()
    else:
        from src.api.v1.infra.user_attributes.user_attributes_client_impl import UserAttributesClientImpl

        return UserAttributesClientImpl()
