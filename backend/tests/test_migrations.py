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
VISUALIZE_JOBS_MIGRATION_PATH = Path(__file__).parent.parent / "app" / "db" / "migrations" / "003_visualize_jobs.sql"
SAVED_LOOKS_PREFERENCES_MIGRATION_PATH = Path(__file__).parent.parent / "app" / "db" / "migrations" / "004_saved_looks_preferences.sql"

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


def test_visualize_jobs_migration_file_exists():
    assert VISUALIZE_JOBS_MIGRATION_PATH.exists(), f"Migration file not found at {VISUALIZE_JOBS_MIGRATION_PATH}"


def test_saved_looks_preferences_migration_file_exists():
    assert SAVED_LOOKS_PREFERENCES_MIGRATION_PATH.exists(), f"Migration file not found at {SAVED_LOOKS_PREFERENCES_MIGRATION_PATH}"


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


def test_visualize_jobs_migration_adds_table():
    """Apply 003_visualize_jobs.sql and verify the polling table exists."""
    base_sql = MIGRATION_PATH.read_text()
    overrides_sql = OVERRIDES_MIGRATION_PATH.read_text()
    visualize_sql = VISUALIZE_JOBS_MIGRATION_PATH.read_text()

    with psycopg2.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(base_sql)
            cur.execute(overrides_sql)
            cur.execute(visualize_sql)
        conn.commit()

        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass(%s)", ("public.visualize_jobs",))
            result = cur.fetchone()[0]
            assert result is not None, "Table 'visualize_jobs' was not created"

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT column_name FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'visualize_jobs'
                """,
            )
            columns = {row[0] for row in cur.fetchall()}

        expected_cols = {
            "id",
            "user_id",
            "status",
            "result_image_path",
            "error_message",
            "created_at",
            "updated_at",
        }
        assert expected_cols.issubset(columns), (
            f"Missing columns in visualize_jobs: {expected_cols - columns}"
        )


def test_saved_looks_preferences_migration_adds_tables():
    """Apply 004_saved_looks_preferences.sql and verify saved-looks/preferences tables exist."""
    base_sql = MIGRATION_PATH.read_text()
    overrides_sql = OVERRIDES_MIGRATION_PATH.read_text()
    visualize_sql = VISUALIZE_JOBS_MIGRATION_PATH.read_text()
    saved_sql = SAVED_LOOKS_PREFERENCES_MIGRATION_PATH.read_text()

    with psycopg2.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(base_sql)
            cur.execute(overrides_sql)
            cur.execute(visualize_sql)
            cur.execute(saved_sql)
        conn.commit()

        with conn.cursor() as cur:
            for table in ("saved_looks", "saved_look_items", "user_preferences"):
                cur.execute("SELECT to_regclass(%s)", (f"public.{table}",))
                result = cur.fetchone()[0]
                assert result is not None, f"Table '{table}' was not created"

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT column_name FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'saved_looks'
                """,
            )
            saved_columns = {row[0] for row in cur.fetchall()}
        assert {"id", "user_id", "name", "cover_image_path", "created_at"}.issubset(saved_columns)

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT column_name FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'user_preferences'
                """,
            )
            pref_columns = {row[0] for row in cur.fetchall()}
        assert {"user_id", "style_archetypes", "favorite_colors", "preferred_occasions", "updated_at"}.issubset(pref_columns)


CHAT_THREADS_MIGRATION_PATH = Path(__file__).parent.parent / "app" / "db" / "migrations" / "006_chat_threads.sql"


def test_chat_threads_migration_file_exists():
    assert CHAT_THREADS_MIGRATION_PATH.exists(), f"Migration file not found at {CHAT_THREADS_MIGRATION_PATH}"


def test_chat_threads_migration_adds_tables_and_columns():
    """Apply 006_chat_threads.sql and verify chat_threads table and chat_messages columns exist."""
    base_sql = MIGRATION_PATH.read_text()
    threads_sql = CHAT_THREADS_MIGRATION_PATH.read_text()

    with psycopg2.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(base_sql)
            cur.execute(threads_sql)
        conn.commit()

        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass(%s)", ("public.chat_threads",))
            result = cur.fetchone()[0]
            assert result is not None, "Table 'chat_threads' was not created"

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT column_name FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'chat_messages'
                """,
            )
            msg_columns = {row[0] for row in cur.fetchall()}
        assert {"thread_id", "attachment_image_path"}.issubset(msg_columns)

