from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0003_entities"
down_revision = "0002_investigations_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "entities",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "investigation_id",
            sa.Integer(),
            sa.ForeignKey("investigations.id"),
            nullable=False,
        ),
        sa.Column(
            "evidence_id",
            sa.Integer(),
            sa.ForeignKey("evidence.id"),
            nullable=False,
        ),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("label", sa.String(), nullable=False),
        sa.Column("start_char", sa.Integer(), nullable=False),
        sa.Column("end_char", sa.Integer(), nullable=False),
    )
    op.create_index("ix_entities_investigation_id", "entities", ["investigation_id"])
    op.create_index("ix_entities_evidence_id", "entities", ["evidence_id"])


def downgrade() -> None:
    op.drop_index("ix_entities_evidence_id", table_name="entities")
    op.drop_index("ix_entities_investigation_id", table_name="entities")
    op.drop_table("entities")
