from src.api.v1.config import settings
from src.api.v1.domain.gateways.llm_gateway import LlmGateway
from src.api.v1.domain.gateways.message_repository import MessageRepository
from src.api.v1.domain.gateways.source_gateway import SourceGateway
from src.api.v1.domain.use_cases.generate_first_messages import GenerateFirstMessages
from src.api.v1.domain.use_cases.get_first_messages import GetFirstMessages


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


def get_message_repository() -> MessageRepository:
    from src.db.dynamo_repository import DynamoMessageRepository

    return DynamoMessageRepository()


def get_generate_use_case() -> GenerateFirstMessages:
    from src.api.v1.services.graph import compiled_graph

    return GenerateFirstMessages(
        message_repository=get_message_repository(),
        graph=compiled_graph,
    )


def get_get_use_case() -> GetFirstMessages:
    return GetFirstMessages(
        message_repository=get_message_repository(),
        generate_use_case=get_generate_use_case(),
    )
