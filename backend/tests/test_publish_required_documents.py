"""Publishing a standard version sets the documents a factory must upload."""
import pytest

from app.models.enums import DocumentType, StandardStatus
from app.models.required_document import RequiredDocument
from app.models.standard import Standard
from app.models.standard_version import StandardVersion
from app.services.standard_service import publish_version

CRITERIA = {"standard_name": "EHS Cement", "sector": "cement",
            "pollutants": {"NOx": 600.0, "SO2": 400.0, "PM": 30.0}}


@pytest.fixture
def draft(db_session, admin):
    def build(**flags):
        standard = Standard(name="EHS Cement", sector="Cement", created_by=admin.id)
        db_session.add(standard)
        db_session.flush()
        version = StandardVersion(standard_id=standard.id, version_number=1,
                                  status=StandardStatus.DRAFT,
                                  extracted_criteria={**CRITERIA, **flags})
        db_session.add(version)
        db_session.commit()
        return version
    return build


def required(db, version):
    return {r.document_type: r.is_required for r in
            db.query(RequiredDocument).filter_by(standard_version_id=version.id)}


def test_publishing_adds_the_required_documents(db_session, admin, draft):
    version = draft(permit_required=True, inspection_required=True)

    publish_version(db_session, version.standard_id, 1, admin.id)

    assert required(db_session, version) == {
        DocumentType.EMISSION: True, DocumentType.SENSORS: True,
        DocumentType.PERMIT: True, DocumentType.INSPECTION: True,
    }


def test_the_inspection_is_optional_unless_agent_1_requires_it(db_session, admin, draft):
    version = draft(permit_required=None, inspection_required=None)

    publish_version(db_session, version.standard_id, 1, admin.id)

    assert required(db_session, version)[DocumentType.PERMIT] is True
    assert required(db_session, version)[DocumentType.INSPECTION] is False


def test_documents_already_set_are_kept(db_session, admin, draft):
    version = draft()
    db_session.add(RequiredDocument(standard_version_id=version.id,
                                    document_type=DocumentType.EMISSION, is_required=True))
    db_session.commit()

    publish_version(db_session, version.standard_id, 1, admin.id)

    assert required(db_session, version) == {DocumentType.EMISSION: True}
