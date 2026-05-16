"""person auth_subject for Supabase JWT sub

Revision ID: 0002
Revises: 0001
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "persons",
        sa.Column("auth_subject", sa.String(length=128), nullable=True),
    )
    op.create_unique_constraint("uq_persons_auth_subject", "persons", ["auth_subject"])


def downgrade() -> None:
    op.drop_constraint("uq_persons_auth_subject", "persons", type_="unique")
    op.drop_column("persons", "auth_subject")
