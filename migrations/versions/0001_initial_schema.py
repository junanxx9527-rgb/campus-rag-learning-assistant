"""initial schema (baseline)

Brings the existing schema under Alembic management. Uses idempotent DDL
(IF NOT EXISTS) plus column-existence checks, so it is safe on a fresh DB,
a legacy DB created by the old init_db, and a dev DB already patched by hand.

Revision ID: 0001_initial
Revises:
Create Date: 2026-06-15
"""
from __future__ import annotations

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

TABLES = [
    """
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        salt TEXT NOT NULL,
        pw_iterations INTEGER NOT NULL DEFAULT 600000,
        role TEXT NOT NULL DEFAULT 'student',
        display_name TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS sessions (
        token TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        expires_at TEXT,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS courses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        description TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL,
        filename TEXT NOT NULL,
        stored_path TEXT NOT NULL,
        size INTEGER DEFAULT 0,
        num_chunks INTEGER DEFAULT 0,
        uploaded_by INTEGER,
        created_at TEXT NOT NULL,
        FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS chunks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        document_id INTEGER NOT NULL,
        course_id INTEGER NOT NULL,
        section TEXT DEFAULT '正文',
        ord INTEGER DEFAULT 0,
        text TEXT NOT NULL,
        FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS knowledge_points (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        keywords TEXT DEFAULT '',
        description TEXT DEFAULT '',
        FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS qa_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        course_id INTEGER NOT NULL,
        question TEXT NOT NULL,
        answer TEXT NOT NULL,
        mode TEXT DEFAULT 'offline',
        citations_json TEXT DEFAULT '[]',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS mistakes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        course_id INTEGER NOT NULL,
        content TEXT NOT NULL,
        my_answer TEXT DEFAULT '',
        correct_answer TEXT DEFAULT '',
        error_type TEXT DEFAULT '',
        knowledge_point_id INTEGER,
        kp_name TEXT DEFAULT '',
        diagnosis_json TEXT DEFAULT '{}',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS study_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        course_id INTEGER NOT NULL,
        activity TEXT NOT NULL,
        minutes REAL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """,
]


def _columns(conn, table: str) -> set[str]:
    return {r[1] for r in conn.exec_driver_sql(f"PRAGMA table_info({table})")}


def upgrade() -> None:
    for ddl in TABLES:
        op.execute(ddl)
    # Backfill columns for legacy DBs created by the old init_db.
    conn = op.get_bind()
    if "expires_at" not in _columns(conn, "sessions"):
        op.execute("ALTER TABLE sessions ADD COLUMN expires_at TEXT")
    if "pw_iterations" not in _columns(conn, "users"):
        op.execute("ALTER TABLE users ADD COLUMN pw_iterations INTEGER NOT NULL DEFAULT 120000")


def downgrade() -> None:
    for table in [
        "study_logs", "mistakes", "qa_history", "knowledge_points",
        "chunks", "documents", "courses", "sessions", "users",
    ]:
        op.execute(f"DROP TABLE IF EXISTS {table}")
