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
    op.execute(
        "ALTER TYPE decision_status "
        "RENAME VALUE 'REFUSED' TO 'REJECTED'"
    )

    # 2. Distinguer création et soumission d'une demande.
    op.add_column(
        "application",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    # Pour les anciennes demandes, utiliser la date connue de soumission.
    op.execute(
        "UPDATE application SET created_at = submitted_at"
    )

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

    op.create_check_constraint(
        "ck_application_submission_state",
        "application",
        "(status = 'DRAFT') = (submitted_at IS NULL)",
    )

    # Une seule demande active pour une usine et une version.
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
    op.add_column(
        "document",
        sa.Column(
            "superseded_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.add_column(
        "document",
        sa.Column(
            "requested_by_decision_id",
            sa.Integer(),
            nullable=True,
        ),
    )

    op.create_foreign_key(
        "fk_document_requested_by_decision",
        "document",
        "decision",
        ["requested_by_decision_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.create_index(
        "ix_document_requested_by_decision_id",
        "document",
        ["requested_by_decision_id"],
    )

    op.create_index(
        "uq_document_active_application_type",
        "document",
        ["application_id", "document_type"],
        unique=True,
        postgresql_where=sa.text("superseded_at IS NULL"),
    )

    # 4. Relier chaque analyse aux documents réellement utilisés.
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