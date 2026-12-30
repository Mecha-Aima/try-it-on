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

    # File storage — local fallback for development when S3 is not configured
    upload_dir: str = "./uploads"

    # Dev user fallback ID for unauthenticated local development
    dev_user_id: str = "dev-user-aimen"

    # Neon Object Storage (S3-compatible).
    # Credentials come from Neon Console → branch → Credentials (storage:read + storage:write).
    # Bucket must exist before first upload (neon buckets create wardrobe-images).
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_endpoint_url_s3: str = ""
    aws_region: str = "us-east-2"
    neon_storage_bucket: str = "wardrobe-images"

    @property
    def s3_configured(self) -> bool:
        return bool(self.aws_access_key_id and self.aws_secret_access_key and self.aws_endpoint_url_s3)

    # OpenRouter VLM prompt enhancement settings
    openrouter_api_key: str = ""
    openrouter_model: str = "qwen/qwen-2.5-7b-instruct"

    # HuggingFace token for hosted inference API
    hf_token: str = ""

    # Optional object-detection fallback for side-by-side/hanger product photos.
    # Disabled by default so normal dev/test runs do not download detector weights.
    enable_object_detector: bool = False
    object_detector_model: str = "IDEA-Research/grounding-dino-tiny"
    object_detector_threshold: float = 0.30

    # Phase 3: CatVTON hosted Space settings
    catvton_space_id: str = "zhengchong/CatVTON"
    catvton_api_name: str = "/submit_function"
    catvton_num_inference_steps: int = 35
    catvton_guidance_scale: float = 2.5
    catvton_seed: int = 42
    catvton_timeout_seconds: int = 180
    # Modal endpoint (deploy/catvton_modal.py); when set it replaces the public Space
    catvton_modal_url: str = ""
    modal_proxy_key: str = ""
    modal_proxy_secret: str = ""

    # Celery — task queue (RabbitMQ broker + optional Postgres result backend)
    celery_broker_url: str = "amqp://guest:guest@localhost:5672//"
    # Set to a SQLAlchemy URL (e.g. db+postgresql://...) to enable Celery result storage.
    # Leave empty to disable — job state is tracked in visualize_jobs instead.
    celery_result_backend: str = ""


settings = Settings()

# huggingface_hub / transformers / open_clip resolve auth tokens from the
# process environment (or a cached OAuth token under ~/.cache/huggingface/token)
# — never from pydantic settings directly. Export explicitly so local model
# loads (e.g. Marqo-FashionSigLIP via open_clip) use our .env token instead of
# silently falling back to a stale/invalid cached token.
if settings.hf_token:
    os.environ["HF_TOKEN"] = settings.hf_token
