from pydantic import PostgresDsn, RedisDsn, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "Eclipse Nexus"
    API_V1_STR: str = "/api/v1"

    POSTGRES_USER: str = "eclipse"
    POSTGRES_PASSWORD: str = "eclipse"
    POSTGRES_SERVER: str = "postgres"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "eclipsedb"
    SQLALCHEMY_DATABASE_URI: PostgresDsn | str = ""

    @field_validator("SQLALCHEMY_DATABASE_URI", mode="before")
    @classmethod
    def assemble_db_connection(cls, v, info):
        if isinstance(v, str) and v:
            return v
        return PostgresDsn.build(
            scheme="postgresql+asyncpg",
            username=info.data.get("POSTGRES_USER", "eclipse"),
            password=info.data.get("POSTGRES_PASSWORD", "eclipse"),
            host=info.data.get("POSTGRES_SERVER", "postgres"),
            port=info.data.get("POSTGRES_PORT", 5432),
            path=info.data.get("POSTGRES_DB", "eclipsedb"),
        )

    REDIS_HOST: str = "redis"
    REDIS_PORT: int = 6379
    REDIS_PASSWORD: str | None = None
    REDIS_URL: RedisDsn | str = ""

    @field_validator("REDIS_URL", mode="before")
    @classmethod
    def assemble_redis_connection(cls, v, info):
        if isinstance(v, str) and v:
            return v
        return RedisDsn.build(
            scheme="redis",
            username="default",
            password=info.data.get("REDIS_PASSWORD"),
            host=info.data.get("REDIS_HOST", "redis"),
            port=info.data.get("REDIS_PORT", 6379),
        )

    MAPBOX_TOKEN: str = ""

    # ``extra="ignore"`` lets the host environment set unrelated env vars
    # (e.g. a generic ``DATABASE_URL`` injected by cloud platforms) without
    # causing Settings() to reject them. Only the fields declared on this
    # class are loaded into ``settings``.
    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
