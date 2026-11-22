"""Write the old French draft history reason in English.

The first version of create_draft wrote "Création du brouillon" in
application_status_history. The code writes no draft row any more, and the
pages hide draft rows, but the text stays in the database: it becomes
"Draft created" (the project is in English).

Revision ID: 7d3e9a1c4b20
Revises: 62f4d0b38c12
Create Date: 2026-11-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "7d3e9a1c4b20"
down_revision: Union[str, None] = "62f4d0b38c12"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FRENCH = "Création du brouillon"
ENGLISH = "Draft created"


def upgrade() -> None:
    op.execute(
        sa.text("UPDATE application_status_history SET reason = :new WHERE reason = :old")
        .bindparams(new=ENGLISH, old=FRENCH)
    )


def downgrade() -> None:
    # Only the rows of the old drafts (None -> DRAFT) had the French text
    op.execute(
        sa.text(
            "UPDATE application_status_history SET reason = :old "
            "WHERE reason = :new AND to_status = 'DRAFT' AND from_status IS NULL"
        ).bindparams(new=ENGLISH, old=FRENCH)
    )
