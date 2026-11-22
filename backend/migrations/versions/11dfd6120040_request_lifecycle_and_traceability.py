"""request lifecycle and traceability

Revision ID: 11dfd6120040
Revises: 025a518070ca
Create Date: 2026-11-11 10:11:40.722872
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "11dfd6120040"
down_revision: Union[str, None] = "025a518070ca"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _column_names(bind, table_name: str) -> set[str]:
    return {
        column["name"]
        for column in sa.inspect(bind).get_columns(table_name)
    }


def _constraint_names(bind, table_name: str) -> set[str]:
    inspector = sa.inspect(bind)
    names = {
        constraint["name"]
        for constraint in inspector.get_check_constraints(table_name)
        if constraint.get("name")
    }
    names.update(
        constraint["name"]
        for constraint in inspector.get_unique_constraints(table_name)
        if constraint.get("name")
    )
    return names


def _index_names(bind, table_name: str) -> set[str]:
    return {
        index["name"]
        for index in sa.inspect(bind).get_indexes(table_name)
        if index.get("name")
    }


def _enum_labels(bind, enum_name: str) -> set[str]:
    rows = bind.execute(
        sa.text(
            "SELECT enumlabel FROM pg_enum "
            "JOIN pg_type ON pg_enum.enumtypid = pg_type.oid "
            "WHERE pg_type.typname = :enum_name"
        ),
        {"enum_name": enum_name},
    ).fetchall()
    return {row[0] for row in rows}


def upgrade() -> None:
    # 1. Ajouter les statuts PostgreSQL.
    # Les nouvelles valeurs doivent être validées avant leur utilisation.
    with op.get_context().autocommit_block():
        for status in (
            "DRAFT",
            "CANCELLED",
            "NEEDS_REVISION",
            "WITHDRAWN",
            "REJECTED",
            "CERTIFIED",
            "CONDITIONALLY_CERTIFIED",
        ):
            op.execute(
                "ALTER TYPE application_status "
                f"ADD VALUE IF NOT EXISTS '{status}'"
            )

        op.execute(
            "ALTER TYPE decision_status "
            "ADD VALUE IF NOT EXISTS 'CORRECTIONS_REQUESTED'"
        )

    # Harmoniser le nom du refus, sans perdre les décisions existantes.
    bind = op.get_bind()
    if "REFUSED" in _enum_labels(bind, "decision_status"):
        op.execute(
            "ALTER TYPE decision_status "
            "RENAME VALUE 'REFUSED' TO 'REJECTED'"
        )

    # 2. Distinguer création et soumission d'une demande.
    bind = op.get_bind()
    if "created_at" not in _column_names(bind, "application"):
        op.add_column(
            "application",
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=True,
            ),
        )
        op.execute(
            "UPDATE application SET created_at = COALESCE(submitted_at, updated_at, now())"
        )
        op.alter_column(
            "application",
            "created_at",
            nullable=False,
            server_default=sa.text("now()"),
        )
    else:
        op.alter_column(
            "application",
            "created_at",
            nullable=False,
            server_default=sa.text("now()"),
        )

    op.alter_column(
        "application",
        "submitted_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=True,
        server_default=None,
    )

    op.alter_column(
        "application",
        "status",
        server_default="DRAFT",
    )

    # Si des décisions existent, aligner le statut du dossier.
    op.execute(
        """
        UPDATE application AS a
        SET status = (
            CASE d.decision::text
                WHEN 'GRANTED' THEN 'CERTIFIED'
                WHEN 'CONDITIONAL' THEN 'CONDITIONALLY_CERTIFIED'
                WHEN 'REJECTED' THEN 'REJECTED'
            END
        )::application_status
        FROM decision AS d
        WHERE d.application_id = a.id
        """
    )

    bind = op.get_bind()
    if "ck_application_submission_state" not in _constraint_names(bind, "application"):
        op.create_check_constraint(
            "ck_application_submission_state",
            "application",
            "(status = 'DRAFT') = (submitted_at IS NULL)",
        )

    # Une seule demande active pour une usine et une version.
    bind = op.get_bind()
    if "uq_application_active_factory_version" not in _index_names(bind, "application"):
        op.create_index(
            "uq_application_active_factory_version",
            "application",
            ["factory_id", "standard_version_id"],
            unique=True,
            postgresql_where=sa.text(
                "status IN ("
                "'DRAFT', 'PENDING', 'PROCESSING', "
                "'ANALYSIS_COMPLETED', 'ERROR', 'NEEDS_REVISION'"
                ")"
            ),
        )

    # 3. Conserver les versions des documents.
    bind = op.get_bind()
    document_columns = _column_names(bind, "document")
    if "superseded_at" not in document_columns:
        op.add_column(
            "document",
            sa.Column(
                "superseded_at",
                sa.DateTime(timezone=True),
                nullable=True,
            ),
        )
    if "requested_by_decision_id" not in document_columns:
        op.add_column(
            "document",
            sa.Column(
                "requested_by_decision_id",
                sa.Integer(),
                nullable=True,
            ),
        )

    document_foreign_keys = {
        fk["name"]
        for fk in sa.inspect(bind).get_foreign_keys("document")
        if fk.get("name")
    }
    if "fk_document_requested_by_decision" not in document_foreign_keys:
        op.create_foreign_key(
            "fk_document_requested_by_decision",
            "document",
            "decision",
            ["requested_by_decision_id"],
            ["id"],
            ondelete="RESTRICT",
        )

    bind = op.get_bind()
    document_indexes = _index_names(bind, "document")
    if "ix_document_requested_by_decision_id" not in document_indexes:
        op.create_index(
            "ix_document_requested_by_decision_id",
            "document",
            ["requested_by_decision_id"],
        )
    if "uq_document_active_application_type" not in document_indexes:
        op.create_index(
            "uq_document_active_application_type",
            "document",
            ["application_id", "document_type"],
            unique=True,
            postgresql_where=sa.text("superseded_at IS NULL"),
        )

    # 4. Relier chaque analyse aux documents réellement utilisés.
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("analysis_document"):
        op.create_table(
            "analysis_document",
            sa.Column(
                "analysis_id",
                sa.Integer(),
                sa.ForeignKey("analysis.id", ondelete="RESTRICT"),
                primary_key=True,
            ),
            sa.Column(
                "document_id",
                sa.Integer(),
                sa.ForeignKey("document.id", ondelete="RESTRICT"),
                primary_key=True,
            ),
        )

    analysis_document_indexes = {
        index["name"]
        for index in inspector.get_indexes("analysis_document")
    }
    if "ix_analysis_document_document_id" not in analysis_document_indexes:
        op.create_index(
            "ix_analysis_document_document_id",
            "analysis_document",
            ["document_id"],
        )

    # 5. Conserver l'historique des changements de statut.
    # Réutiliser l'enum existant au lieu de le créer une seconde fois.
    application_status = postgresql.ENUM(
        name="application_status",
        create_type=False,
    )

    bind = op.get_bind()
    if not sa.inspect(bind).has_table("application_status_history"):
        op.create_table(
            "application_status_history",
            sa.Column(
                "id",
                sa.Integer(),
                primary_key=True,
            ),
            sa.Column(
                "application_id",
                sa.Integer(),
                sa.ForeignKey("application.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "from_status",
                application_status,
                nullable=True,
            ),
            sa.Column(
                "to_status",
                application_status,
                nullable=False,
            ),
            sa.Column(
                "changed_by",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "changed_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
            sa.Column(
                "reason",
                sa.Text(),
                nullable=False,
            ),
        )

    bind = op.get_bind()
    history_indexes = _index_names(bind, "application_status_history")
    if "ix_application_status_history_application_id" not in history_indexes:
        op.create_index(
            "ix_application_status_history_application_id",
            "application_status_history",
            ["application_id"],
        )

    # 6. Autoriser plusieurs décisions par demande.
    # Retrouver le nom réel de la contrainte dans PostgreSQL.
    inspector = sa.inspect(op.get_bind())

    constraints = [
        constraint
        for constraint in inspector.get_unique_constraints("decision")
        if constraint["column_names"] == ["application_id"]
    ]

    if len(constraints) != 1:
        raise RuntimeError(
            "Contrainte UNIQUE sur decision.application_id "
            "introuvable ou ambiguë."
        )

    op.drop_constraint(
        constraints[0]["name"],
        "decision",
        type_="unique",
    )

    # L'unicité sur decision.analysis_id reste inchangée.


def downgrade() -> None:
    # Un retour arrière pourrait supprimer des preuves et de l'historique.
    # Il nécessite une procédure dédiée et une vérification des données.
    raise NotImplementedError(
        "Retour arrière automatique non pris en charge : "
        "préparer une migration de retour adaptée aux données."
    )