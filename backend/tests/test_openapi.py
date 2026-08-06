"""Tests verifying the OpenAPI contract validates and matches the FastAPI app's schema."""

import json
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from openapi_spec_validator import validate

OPENAPI_YAML = Path(__file__).parent.parent.parent / "openapi.yaml"


def test_openapi_yaml_exists():
    assert OPENAPI_YAML.exists(), f"openapi.yaml not found at {OPENAPI_YAML}"


def test_openapi_yaml_validates():
    """openapi.yaml must conform to OpenAPI 3.0.x specification."""
    spec = yaml.safe_load(OPENAPI_YAML.read_text())
    # validate() raises ValidationError on spec violations
    validate(spec)


def test_openapi_yaml_has_required_paths():
    """All contractual paths must be present."""
    spec = yaml.safe_load(OPENAPI_YAML.read_text())
    paths = set(spec.get("paths", {}).keys())

    required_paths = {
        "/health",
        "/auth/me",
        "/wardrobe/upload",
        "/wardrobe/items",
        "/wardrobe/items/{item_id}",
        "/chat/threads",
        "/chat/threads/{thread_id}",
        "/chat/upload-attachment",
        "/chat/message",
        "/chat/anchor",
        "/avatar/upload",
        "/avatar",
        "/visualize",
        "/visualize/{job_id}",
        "/saved-looks",
        "/saved-looks/{saved_look_id}",
        "/users/me/preferences",
    }
    missing = required_paths - paths
    assert not missing, f"Missing paths in openapi.yaml: {missing}"


def test_openapi_yaml_no_auth_signup_login():
    """Confirm signup/login/refresh are NOT in the contract (NeonDB Auth owns them)."""
    spec = yaml.safe_load(OPENAPI_YAML.read_text())
    paths = set(spec.get("paths", {}).keys())
    for removed_path in ("/auth/signup", "/auth/login", "/auth/refresh"):
        assert removed_path not in paths, (
            f"{removed_path} should not be in the contract — NeonDB Auth handles it"
        )


def test_fastapi_openapi_json_validates():
    """The FastAPI-generated /openapi.json must also pass spec validation."""
    # Import app here to avoid DB connections at module load time
    import os
    os.environ.setdefault("DATABASE_URL", "postgresql://stub:stub@localhost/stub")
    os.environ.setdefault("NEON_AUTH_JWKS_URL", "https://example.com/.well-known/jwks.json")
    os.environ.setdefault("CHROMA_PATH", "/tmp/chroma_test")

    from app.main import app

    client = TestClient(app, raise_server_exceptions=False)
    response = client.get("/openapi.json")
    assert response.status_code == 200

    spec = response.json()
    validate(spec)


def test_fastapi_openapi_json_has_required_paths():
    """FastAPI's generated schema must expose all contracted paths."""
    import os
    os.environ.setdefault("DATABASE_URL", "postgresql://stub:stub@localhost/stub")
    os.environ.setdefault("NEON_AUTH_JWKS_URL", "https://example.com/.well-known/jwks.json")
    os.environ.setdefault("CHROMA_PATH", "/tmp/chroma_test")

    from app.main import app

    client = TestClient(app, raise_server_exceptions=False)
    spec = client.get("/openapi.json").json()
    paths = set(spec.get("paths", {}).keys())

    required_paths = {
        "/health",
        "/auth/me",
        "/wardrobe/upload",
        "/wardrobe/items",
        "/wardrobe/items/{item_id}",
        "/chat/threads",
        "/chat/threads/{thread_id}",
        "/chat/upload-attachment",
        "/chat/message",
        "/chat/anchor",
        "/visualize",
        "/visualize/{job_id}",
        "/saved-looks",
        "/saved-looks/{saved_look_id}",
        "/users/me/preferences",
    }
    missing = required_paths - paths
    assert not missing, f"FastAPI schema missing paths: {missing}"
