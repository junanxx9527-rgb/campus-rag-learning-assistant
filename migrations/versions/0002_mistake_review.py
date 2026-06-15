"""mistake review loop: review_status + reviewed_at

Adds per-mistake review state so the 诊断→复习→掌握 loop can close:
a mistake marked 'mastered' no longer counts against knowledge mastery
or appears as an active weak point.

Idempotent (column-existence checks) so it is safe on legacy/hand-patched DBs.

Revision ID: 0002_mistake_review
Revises: 0001_initial
Create Date: 2026-06-15
"""
from __future__ import annotations

from alembic import op

revision = "0002_mistake_review"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def _columns(conn, table: str) -> set[str]:
    return {r[1] for r in conn.exec_driver_sql(f"PRAGMA table_info({table})")}


def upgrade() -> None:
    conn = op.get_bind()
    cols = _columns(conn, "mistakes")
    if "review_status" not in cols:
        op.execute("ALTER TABLE mistakes ADD COLUMN review_status TEXT NOT NULL DEFAULT 'pending'")
    if "reviewed_at" not in cols:
        op.execute("ALTER TABLE mistakes ADD COLUMN reviewed_at TEXT")


def downgrade() -> None:
    # SQLite < 3.35 无法 DROP COLUMN；此处置空以保持可降级（列保留不影响旧版本）。
    op.execute("UPDATE mistakes SET review_status='pending', reviewed_at=NULL")
