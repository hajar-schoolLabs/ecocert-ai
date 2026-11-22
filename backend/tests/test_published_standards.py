"""The factory sees the published standards, even when a criterion has no weight."""
from datetime import datetime, timezone

from app.models.criterion import Criterion
from app.models.enums import StandardStatus
from app.models.standard import Standard
from app.models.standard_version import StandardVersion


def test_a_criterion_without_weight_does_not_break_the_list(client, db_session, admin, register_and_login):
    standard = Standard(name="IFC EHS Cement", sector="Cement", created_by=admin.id)
    db_session.add(standard)
    db_session.flush()
    version = StandardVersion(standard_id=standard.id, version_number=1, status=StandardStatus.PUBLISHED,
                              extracted_criteria={}, validated_by=admin.id,
                              published_at=datetime.now(timezone.utc))
    db_session.add(version)
    db_session.flush()
    # weight and is_blocking are optional since migration 62f4d0b38c12
    db_session.add(Criterion(standard_version_id=version.id, code="NOx", label="NOx", operator="<=",
                             threshold_value=400, unit="mg/Nm3", comparison_basis="Annual average",
                             weight=None, is_blocking=None))
    db_session.commit()

    response = client.get("/api/standards/published", headers=register_and_login("f@example.com"))

    assert response.status_code == 200, response.text
    criterion = response.json()[0]["criteria"][0]
    assert criterion["weight"] is None and criterion["is_blocking"] is None
