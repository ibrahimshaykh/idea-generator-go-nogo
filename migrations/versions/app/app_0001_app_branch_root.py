"""app branch root

Revision ID: app_0001
Revises: 0001_initial_schema
Create Date: 2026-12-01 03:01:09.458197
"""
from alembic import op
import sqlalchemy as sa


revision = 'app_0001'
down_revision = '0001_initial_schema'
branch_labels = ('app',)
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
