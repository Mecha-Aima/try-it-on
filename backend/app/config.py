"""Application settings loaded from environment variables."""

import os

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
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

    # HuggingFace token for hosted inference API
    hf_token: str = ""

    # Phase 3: CatVTON hosted Space settings
    catvton_space_id: str = "zhengchong/CatVTON"
    catvton_api_name: str = "/submit_function_p2p"
    catvton_num_inference_steps: int = 35
    catvton_guidance_scale: float = 2.5
    catvton_seed: int = 42
    catvton_timeout_seconds: int = 180


settings = Settings()

# huggingface_hub / transformers / open_clip resolve auth tokens from the
# process environment (or a cached OAuth token under ~/.cache/huggingface/token)
# — never from pydantic settings directly. Export explicitly so local model
# loads (e.g. Marqo-FashionSigLIP via open_clip) use our .env token instead of
# silently falling back to a stale/invalid cached token.
if settings.hf_token:
    os.environ["HF_TOKEN"] = settings.hf_token
