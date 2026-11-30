"""initial schema: every table of Guide Figure 1 (JOINT, FROZEN)

Revision ID: 0001_initial_schema
Revises:
"""
from pathlib import Path

from alembic import op

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

_SQL = Path(__file__).resolve().parents[2] / "schemas" / "sql" / "0001_initial_schema.sql"


def upgrade() -> None:
    op.execute(_SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    for t in ("chunks", "ingestion_runs", "niche_stats", "card_sources", "cards", "niches", "conversations",
              "traces_index", "approvals", "dimension_scores", "verdicts", "idea_versions", "ideas", "profiles", "users"):
        op.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
