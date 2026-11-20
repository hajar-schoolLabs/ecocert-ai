"""Allow criterion weight and blocking to remain unspecified.

Revision ID: 62f4d0b38c12
Revises: 11dfd6120040
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "62f4d0b38c12"
down_revision: Union[str, None] = "11dfd6120040"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "criterion",
        "weight",
        existing_type=sa.Numeric(precision=5, scale=2),
        existing_nullable=False,
        nullable=True,
    )
    op.alter_column(
        "criterion",
        "is_blocking",
        existing_type=sa.Boolean(),
        existing_nullable=False,
        existing_server_default=sa.text("false"),
        nullable=True,
        server_default=None,
    )


def downgrade() -> None:
    has_unspecified_values = op.get_bind().execute(
        sa.text(
            "SELECT 1 FROM criterion "
            "WHERE weight IS NULL OR is_blocking IS NULL LIMIT 1"
        )
    ).first()
    if has_unspecified_values is not None:
        raise RuntimeError(
            "Cannot restore required criterion fields while NULL values exist."
        )

    op.alter_column(
        "criterion",
        "is_blocking",
        existing_type=sa.Boolean(),
        existing_nullable=True,
        existing_server_default=None,
        nullable=False,
        server_default=sa.text("false"),
    )
    op.alter_column(
        "criterion",
        "weight",
        existing_type=sa.Numeric(precision=5, scale=2),
        existing_nullable=True,
        nullable=False,
    )
