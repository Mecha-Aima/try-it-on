"""FastAPI application entry point."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.models.schemas import HealthResponse
from app.routes import auth, avatar, chat, preferences, saved_looks, test_ai, visualize, wardrobe

app = FastAPI(
    title="Try-it-on API",
    description="AI-powered virtual wardrobe and outfit recommendation assistant.",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS — allow all origins in development; lock down in production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve uploaded images as static files
_upload_dir = Path(settings.upload_dir)
_upload_dir.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(_upload_dir)), name="uploads")

# Routers
app.include_router(auth.router)
app.include_router(wardrobe.router)
app.include_router(chat.router)
app.include_router(avatar.router)
app.include_router(visualize.router)
app.include_router(saved_looks.router)
app.include_router(preferences.router)
app.include_router(test_ai.router)


@app.get("/health", response_model=HealthResponse, tags=["health"])
def health_check() -> HealthResponse:
    """Liveness check — returns 200 if the server is running."""
    return HealthResponse(status="ok")
