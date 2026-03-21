from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    google_api_key: str = ""
    use_mock_longterm_memory: bool = True
    use_mock_user_attributes: bool = True
    aws_default_region: str = "ap-northeast-1"
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    dynamodb_table_name: str = "first_messages"
    dynamodb_endpoint_url: str = ""
    llm_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "gemma3"
    log_level: str = "DEBUG"
    log_format: str = "console"

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
