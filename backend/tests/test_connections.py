"""Connectivity test suite for Backend environment configuration.

Verifies:
1. Postgres NeonDB connection (DATABASE_URL)
2. JWKS endpoint accessibility (NEON_AUTH_JWKS_URL)
3. Local ChromaDB initialization (CHROMA_PATH)
"""

import os
from pathlib import Path
import psycopg2
import pytest
import requests
import chromadb


def load_env_file():
    """Helper to load backend/.env variables into os.environ if not set."""
    env_path = Path(__file__).parent.parent / ".env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if k not in os.environ:
                    os.environ[k] = v.strip("\"'")


load_env_file()

DATABASE_URL = os.environ.get("DATABASE_URL", "")
NEON_AUTH_JWKS_URL = os.environ.get("NEON_AUTH_JWKS_URL", "")
CHROMA_PATH = os.environ.get("CHROMA_PATH", "./chroma_data")


def test_neondb_postgres_connection():
    """Verify backend can connect to NeonDB Postgres and execute a query."""
    assert DATABASE_URL, "DATABASE_URL is not set in backend/.env"
    
    conn = psycopg2.connect(DATABASE_URL)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT version();")
            version = cur.fetchone()[0]
            assert "PostgreSQL" in version, f"Unexpected DB version string: {version}"
            
            # Check table presence
            cur.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema='public';"
            )
            tables = {row[0] for row in cur.fetchall()}
            assert {"wardrobe_items", "chat_messages", "avatars"}.issubset(tables), (
                f"Missing expected tables in NeonDB: {tables}"
            )
    finally:
        conn.close()


def test_neon_auth_jwks_url_connection():
    """Verify backend can reach the Neon Auth JWKS endpoint and retrieve public keys."""
    assert NEON_AUTH_JWKS_URL, "NEON_AUTH_JWKS_URL is not set in backend/.env"
    
    resp = requests.get(NEON_AUTH_JWKS_URL, timeout=10)
    assert resp.status_code == 200, (
        f"JWKS endpoint returned status code {resp.status_code}: {resp.text}"
    )
    
    data = resp.json()
    assert "keys" in data, f"JWKS response missing 'keys' field: {data}"


def test_chromadb_local_store():
    """Verify local ChromaDB vector store can be initialized and queried."""
    client = chromadb.PersistentClient(path=CHROMA_PATH)
    collection = client.get_or_create_collection("connection_test")
    assert collection is not None
    assert collection.name == "connection_test"
