"""Application configuration via pydantic-settings."""
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # LLM
    llm_base_url: str = "https://api.road2all.com/v1"
    llm_api_key: str = "sk-placeholder"
    llm_model: str = "gpt-4o-mini"

    # Cron
    cron_hour: int = 2
    cron_minute: int = 0

    # Database
    database_url: str = "sqlite+aiosqlite:///./data/receptionist.db"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
