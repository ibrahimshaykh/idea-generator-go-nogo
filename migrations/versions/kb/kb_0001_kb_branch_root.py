"""kb branch root

Revision ID: kb_0001
Revises: 0001_initial_schema
Create Date: 2026-12-01 03:01:21.714106
"""
from alembic import op
import sqlalchemy as sa


revision = 'kb_0001'
down_revision = '0001_initial_schema'
branch_labels = ('kb',)
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
