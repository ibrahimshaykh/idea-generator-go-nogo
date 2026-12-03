"""Index the M2 idea history and verdict lookups without changing stored rows."""

from alembic import op

revision = "app_0002"
down_revision = "app_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ideas_user_id_idx", "ideas", ["user_id", "id"])
    op.create_index("verdicts_history_idx", "verdicts", ["version_id", "id"])


def downgrade() -> None:
    op.drop_index("verdicts_history_idx", table_name="verdicts")
    op.drop_index("ideas_user_id_idx", table_name="ideas")
