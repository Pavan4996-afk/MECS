from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0004_relationships"
down_revision = "0003_entities"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "relationships",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "investigation_id",
            sa.Integer(),
            sa.ForeignKey("investigations.id"),
            nullable=False,
        ),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column("relation", sa.String(), nullable=False),
        sa.Column("object", sa.String(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("evidence_json", sa.Text(), nullable=False, server_default="[]"),
    )
    op.create_index(
        "ix_relationships_investigation_id", "relationships", ["investigation_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_relationships_investigation_id", table_name="relationships")
    op.drop_table("relationships")
