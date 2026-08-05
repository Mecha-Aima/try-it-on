"""Application settings loaded from environment variables."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # NeonDB
    database_url: str

    # NeonDB Auth (Stack Auth) — JWKS endpoint for JWT verification.
    # Find this in your NeonDB project → Auth → API keys.
    # Format: https://api.stack-auth.com/api/v1/projects/<project_id>/.well-known/jwks.json
    neon_auth_jwks_url: str

    # ChromaDB
    chroma_path: str = "./chroma_data"

    # File storage (local for Phase 0)
    upload_dir: str = "./uploads"


settings = Settings()
