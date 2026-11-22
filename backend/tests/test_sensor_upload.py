"""Sensor logs must be a CSV: Agent 3 reads them as a table."""
from datetime import datetime, timezone
from pathlib import Path

from app.models.enums import DocumentType, StandardStatus
from app.models.required_document import RequiredDocument
from app.models.standard import Standard
from app.models.standard_version import StandardVersion

FIXTURES = Path(__file__).parent / "fixtures"


def test_a_pdf_is_refused_as_sensor_logs_and_a_csv_is_accepted(
    client, db_session, admin, register_and_login,
):
    standard = Standard(name="EHS Cement", sector="Cement", created_by=admin.id)
    db_session.add(standard)
    db_session.flush()
    version = StandardVersion(standard_id=standard.id, version_number=1, status=StandardStatus.PUBLISHED,
                              extracted_criteria={}, validated_by=admin.id,
                              published_at=datetime.now(timezone.utc))
    db_session.add(version)
    db_session.flush()
    db_session.add(RequiredDocument(standard_version_id=version.id,
                                    document_type=DocumentType.SENSORS, is_required=True))
    db_session.commit()
    headers = register_and_login("factory@example.com")
    app_id = client.post("/api/applications", json={"standard_version_id": version.id},
                         headers=headers).json()["id"]
    url = f"/api/applications/{app_id}/documents"

    with open(FIXTURES / "atlas_cement_permit.pdf", "rb") as pdf:
        refused = client.post(url, headers=headers, data={"document_type": "SENSORS"},
                              files={"file": ("sensors.pdf", pdf, "application/pdf")})
    with open(FIXTURES / "atlas_cement_sensor_logs.csv", "rb") as csv:
        accepted = client.post(url, headers=headers, data={"document_type": "SENSORS"},
                               files={"file": ("sensors.csv", csv, "text/csv")})

    assert refused.status_code == 422
    assert "CSV" in refused.json()["detail"]
    assert accepted.status_code == 201, accepted.text
