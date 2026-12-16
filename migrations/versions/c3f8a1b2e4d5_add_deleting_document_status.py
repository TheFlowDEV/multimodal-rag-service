"""add DELETING document status

Revision ID: c3f8a1b2e4d5
Revises: 96988717edd7
Create Date: 2026-12-17 01:36:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "c3f8a1b2e4d5"
down_revision: str | Sequence[str] | None = "96988717edd7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("filepreprocessingstatus", "documents", type_="check")
    op.create_check_constraint(
        "filepreprocessingstatus",
        "documents",
        "status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED', 'DELETING')",
    )


def downgrade() -> None:
    op.drop_constraint("filepreprocessingstatus", "documents", type_="check")
    op.create_check_constraint(
        "filepreprocessingstatus",
        "documents",
        "status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')",
    )
