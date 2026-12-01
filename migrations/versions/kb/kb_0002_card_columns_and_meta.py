"""kb: card source/url/fetched_at/niche_tags columns, kb_meta (kb_index_version), filter indexes

Revision ID: kb_0002
Revises: kb_0001
Create Date: 2026-12-02 00:00:00

The joint base schema keeps `cards` source-agnostic (platform rows live in `card_sources`). The KB service needs the primary source, the
canonical url, the fetch date and ALL niche tags on the card itself to answer filters without a join, and a place to keep the
`kb_index_version` that invalidates the retrieval cache. Idempotent (IF NOT EXISTS) so a re-run is harmless.
"""

from alembic import op

revision = "kb_0002"
down_revision = "kb_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE cards ADD COLUMN IF NOT EXISTS source TEXT NOT NULL DEFAULT 'unknown'")
    op.execute("ALTER TABLE cards ADD COLUMN IF NOT EXISTS url TEXT NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE cards ADD COLUMN IF NOT EXISTS fetched_at DATE")
    op.execute("ALTER TABLE cards ADD COLUMN IF NOT EXISTS niche_tags TEXT[] NOT NULL DEFAULT '{}'")
    op.execute("CREATE TABLE IF NOT EXISTS kb_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    op.execute("INSERT INTO kb_meta (key, value) VALUES ('kb_index_version', '0') ON CONFLICT (key) DO NOTHING")
    op.execute("CREATE INDEX IF NOT EXISTS cards_published_idx ON cards (published_at)")
    op.execute("CREATE INDEX IF NOT EXISTS cards_source_idx ON cards (source)")
    op.execute("CREATE INDEX IF NOT EXISTS card_sources_platform_idx ON card_sources (platform)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS card_sources_platform_idx")
    op.execute("DROP INDEX IF EXISTS cards_source_idx")
    op.execute("DROP INDEX IF EXISTS cards_published_idx")
    op.execute("DROP TABLE IF EXISTS kb_meta")
    for column in ("niche_tags", "fetched_at", "url", "source"):
        op.execute(f"ALTER TABLE cards DROP COLUMN IF EXISTS {column}")
