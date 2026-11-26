from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    database_url: str
    sql_echo: bool = False
    graphql_introspection: bool = True
    secret_key: str = Field(min_length=32)
    access_token_minutes: int = 15


settings = Settings()
