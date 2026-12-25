from typing import List, Union
from pydantic import AnyHttpUrl, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

DEFAULT_DATABASE_URL = (
    "postgresql+asyncpg://barberq:barberq_password@postgres:5432/barberq_db"
)
DEFAULT_JWT_SECRET = "super-secret-barberq-jwt-key-change-in-production-min32chars"


class Settings(BaseSettings):
    PROJECT_NAME: str = "BarberQ API"
    VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    API_V1_STR: str = "/api/v1"

    # Set to "1" by Vercel in builds and functions
    VERCEL: str = ""

    # PostgreSQL Database
    POSTGRES_SERVER: str = "postgres"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "barberq"
    POSTGRES_PASSWORD: str = "barberq_password"
    POSTGRES_DB: str = "barberq_db"
    DATABASE_URL: str = DEFAULT_DATABASE_URL

    # Security & JWT
    JWT_SECRET: str = DEFAULT_JWT_SECRET
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # CORS
    CORS_ORIGINS: Union[List[str], str] = [
        "http://localhost:5173",
        "http://localhost:8080",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:8080",
    ]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",")]
        elif isinstance(v, str) and v.startswith("["):
            import json
            return json.loads(v)
        return v

    @field_validator("DATABASE_URL")
    @classmethod
    def use_asyncpg_driver(cls, v: str) -> str:
        """Accept the Postgres URLs that hosted providers hand out.

        asyncpg takes `ssl` instead of libpq's `sslmode` and rejects other libpq
        options such as `channel_binding`, so only the SSL mode is carried over.
        """
        v = v.strip().strip("'\"").strip()  # Easily picked up when pasting
        url = make_url(v)
        if url.drivername.split("+")[0] not in ("postgres", "postgresql"):
            return v
        sslmode = url.query.get("sslmode") or url.query.get("ssl")
        url = url.set(
            drivername="postgresql+asyncpg",
            query={"ssl": sslmode} if sslmode else {},
        )
        return url.render_as_string(hide_password=False)

    @model_validator(mode="after")
    def require_vercel_env(self) -> "Settings":
        """The defaults are public in the repository, so never deploy with them."""
        if self.VERCEL:
            missing = []
            if self.DATABASE_URL == DEFAULT_DATABASE_URL:
                missing.append("DATABASE_URL")
            if self.JWT_SECRET == DEFAULT_JWT_SECRET:
                missing.append("JWT_SECRET")
            if missing:
                raise ValueError(
                    f"Set {' and '.join(missing)} in the Vercel project's environment variables"
                )
        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
        hide_input_in_errors=True,
    )


settings = Settings()
