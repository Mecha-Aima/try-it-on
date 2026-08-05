"""Tests verifying the NeonDB migration runs cleanly.

Uses the real DATABASE_URL from the environment. Skipped if DATABASE_URL is unset.
"""

import os
from pathlib import Path

import psycopg2
import pytest

DATABASE_URL = os.environ.get("DATABASE_URL", "")
MIGRATION_PATH = Path(__file__).parent.parent / "app" / "db" / "migrations" / "001_initial.sql"
OVERRIDES_MIGRATION_PATH = Path(__file__).parent.parent / "app" / "db" / "migrations" / "002_wardrobe_overrides.sql"

pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="DATABASE_URL not set — skipping migration tests",
)


def test_migration_file_exists():
    assert MIGRATION_PATH.exists(), f"Migration file not found at {MIGRATION_PATH}"


def test_migrations_run_clean():
    """Apply 001_initial.sql and verify all tables exist with expected columns."""
    sql = MIGRATION_PATH.read_text()

    with psycopg2.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
        conn.commit()

        # Verify all three tables exist
        with conn.cursor() as cur:
            for table in ("wardrobe_items", "chat_messages", "avatars"):
                cur.execute(
                    "SELECT to_regclass(%s)",
                    (f"public.{table}",),
                )
                result = cur.fetchone()[0]
                assert result is not None, f"Table '{table}' was not created"

        # Verify wardrobe_items columns
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'wardrobe_items'
                """,
            )
            columns = {row[0] for row in cur.fetchall()}

        expected_wardrobe_cols = {
            "id", "user_id", "image_path", "status",
            "category", "occasion_tags", "color", "embedding_id", "created_at",
        }
        assert expected_wardrobe_cols.issubset(columns), (
            f"Missing columns in wardrobe_items: {expected_wardrobe_cols - columns}"
        )

        # Verify user_id is TEXT (not UUID) in all tables
        with conn.cursor() as cur:
            for table in ("wardrobe_items", "chat_messages", "avatars"):
                cur.execute(
                    """
                    SELECT data_type FROM information_schema.columns
                    WHERE table_schema = 'public'
                      AND table_name = %s
                      AND column_name = 'user_id'
                    """,
                    (table,),
                )
                row = cur.fetchone()
                assert row is not None, f"user_id column missing in {table}"
                assert row[0] == "text", (
                    f"user_id in {table} should be TEXT (Stack Auth ID), got {row[0]}"
                )

        # Verify neon_auth schema exists (NeonDB Auth must be enabled)
        with conn.cursor() as cur:
            cur.execute(
                "SELECT schema_name FROM information_schema.schemata WHERE schema_name = 'neon_auth'"
            )
            schema_row = cur.fetchone()
            assert schema_row is not None, (
                "neon_auth schema not found — ensure NeonDB Auth is enabled on this project"
            )


def test_overrides_migration_file_exists():
    assert OVERRIDES_MIGRATION_PATH.exists(), f"Migration file not found at {OVERRIDES_MIGRATION_PATH}"


def test_overrides_migration_adds_columns():
    """Apply 002_wardrobe_overrides.sql and verify name/material/season columns exist."""
    base_sql = MIGRATION_PATH.read_text()
    overrides_sql = OVERRIDES_MIGRATION_PATH.read_text()

    with psycopg2.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(base_sql)
            cur.execute(overrides_sql)
        conn.commit()

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT column_name FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'wardrobe_items'
                """,
            )
            columns = {row[0] for row in cur.fetchall()}

        expected_new_cols = {"name", "material", "season"}
        assert expected_new_cols.issubset(columns), (
            f"Missing manual-override columns in wardrobe_items: {expected_new_cols - columns}"
        )
