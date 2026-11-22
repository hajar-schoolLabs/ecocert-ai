from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.models.application import Application
from app.models.criterion import Criterion
from app.models.criterion_result import CriterionResult
from app.models.enums import StandardStatus
from app.models.required_document import RequiredDocument
from app.models.standard import Standard
from app.models.standard_version import StandardVersion
from app.schemas.criterion import CriterionInput
from app.services import standard_service


class FakeQuery:
    def __init__(self, values, on_delete=None):
        self.values = values
        self.on_delete = on_delete

    def filter(self, *conditions):
        return self

    def order_by(self, *columns):
        return self

    def all(self):
        return list(self.values) if isinstance(self.values, list) else []

    def first(self):
        if isinstance(self.values, list):
            return self.values[0] if self.values else None
        return self.values

    def delete(self, synchronize_session=False):
        if self.on_delete:
            return self.on_delete()
        return 0


class FakeSession:
    def __init__(
        self,
        standard=None,
        versions=None,
        application=None,
        remaining_version=None,
    ):
        self.standard = standard or SimpleNamespace(id=1)
        self.versions = versions or []
        self.application = application
        self.remaining_version = remaining_version
        self.criteria = []
        self.criterion_id_rows = []
        self.criterion_result = None
        self.deleted = []
        self.committed = False
        self.rolled_back = False

    def query(self, entity):
        if entity is Standard:
            return FakeQuery(self.standard)
        if entity is StandardVersion:
            return FakeQuery(self.versions)
        if entity is Application:
            return FakeQuery(self.application)
        if entity is RequiredDocument:
            return FakeQuery([])
        if entity is Criterion:
            return FakeQuery(self.criteria, self._clear_criteria)
        if entity is CriterionResult:
            return FakeQuery(self.criterion_result)

        model = getattr(entity, "class_", None)
        if model is StandardVersion:
            return FakeQuery(self.remaining_version)
        if model is Criterion:
            return FakeQuery(self.criterion_id_rows)
        if model is CriterionResult:
            return FakeQuery(self.criterion_result)
        if model is Application:
            return FakeQuery(self.application)
        raise AssertionError(f"Unexpected query entity: {entity}")

    def _clear_criteria(self):
        count = len(self.criteria)
        self.criteria.clear()
        return count

    def add_all(self, rows):
        self.criteria.extend(rows)

    def delete(self, row):
        self.deleted.append(row)

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


def criterion_input(**overrides):
    values = {
        "code": "NOx",
        "label": "NOx",
        "operator": "<=",
        "threshold_value": "50",
        "unit": "mg/Nm3",
        "comparison_basis": "Dry gas, reference oxygen",
        "weight": "20",
        "is_blocking": False,
    }
    values.update(overrides)
    return CriterionInput.model_validate(values)


def test_non_optional_criterion_fields_are_required():
    values = criterion_input().model_dump()
    for field in (
        "code",
        "label",
        "operator",
        "threshold_value",
        "unit",
        "comparison_basis",
    ):
        incomplete = values.copy()
        del incomplete[field]
        with pytest.raises(ValidationError):
            CriterionInput.model_validate(incomplete)


def test_weight_and_blocking_are_optional():
    values = criterion_input().model_dump()
    values.pop("weight")
    values.pop("is_blocking")

    criterion = CriterionInput.model_validate(values)

    assert criterion.weight is None
    assert criterion.is_blocking is None


@pytest.mark.parametrize("weight", ["-0.01", "100.01", "1.234"])
def test_optional_weight_keeps_its_range_and_precision_validation(weight):
    with pytest.raises(ValidationError):
        criterion_input(weight=weight)


@pytest.mark.parametrize("field", ["code", "label", "unit", "comparison_basis"])
def test_required_criterion_text_fields_must_not_be_blank(field):
    with pytest.raises(ValidationError):
        criterion_input(**{field: "   "})


def test_published_version_criteria_cannot_be_replaced():
    raw = {"pollutants": {"NOx": 50}}
    version = SimpleNamespace(
        id=1,
        status=StandardStatus.PUBLISHED,
        extracted_criteria=raw,
    )
    db = FakeSession(versions=[version])

    with pytest.raises(HTTPException) as error:
        standard_service.replace_validated_criteria(
            db, 1, 1, [criterion_input()]
        )

    assert error.value.status_code == 409
    assert version.extracted_criteria == raw
    assert not db.committed


def test_criteria_save_keeps_raw_extraction_separate():
    raw = {"pollutants": {"NOx": 50}, "additional_requirements": ["Permit"]}
    version = SimpleNamespace(
        id=1,
        status=StandardStatus.DRAFT,
        extracted_criteria=raw,
    )
    db = FakeSession(versions=[version])

    saved = standard_service.replace_validated_criteria(
        db, 1, 1, [criterion_input()]
    )

    assert len(saved) == 1
    assert saved[0].standard_version_id == version.id
    assert saved[0].threshold_value == Decimal("50")
    assert saved[0].weight == Decimal("20")
    assert saved[0].is_blocking is False
    assert version.extracted_criteria == raw
    assert db.committed


def test_criteria_save_accepts_undefined_weight_and_blocking():
    raw = {"pollutants": {"PM": 25}}
    version = SimpleNamespace(
        id=1,
        status=StandardStatus.DRAFT,
        extracted_criteria=raw,
    )
    db = FakeSession(versions=[version])
    values = criterion_input().model_dump()
    values.pop("weight")
    values.pop("is_blocking")

    saved = standard_service.replace_validated_criteria(
        db, 1, 1, [CriterionInput.model_validate(values)]
    )

    assert len(saved) == 1
    assert saved[0].weight is None
    assert saved[0].is_blocking is None
    assert db.committed


def test_standard_delete_refuses_published_versions():
    standard = SimpleNamespace(id=1)
    version = SimpleNamespace(
        id=1,
        status=StandardStatus.PUBLISHED,
        source_document_key=None,
    )
    db = FakeSession(standard=standard, versions=[version])

    with pytest.raises(HTTPException) as error:
        standard_service.delete_standard(db, standard.id)

    assert error.value.status_code == 409
    # assert "brouillon" in error.value.detail
    assert "draft" in error.value.detail
    assert not db.committed


def test_standard_delete_refuses_versions_referenced_by_applications():
    standard = SimpleNamespace(id=1)
    version = SimpleNamespace(
        id=1,
        status=StandardStatus.DRAFT,
        source_document_key=None,
    )
    db = FakeSession(
        standard=standard,
        versions=[version],
        application=SimpleNamespace(id=4),
    )

    with pytest.raises(HTTPException) as error:
        standard_service.delete_standard(db, standard.id)

    assert error.value.status_code == 409
    # assert "demandes" in error.value.detail
    assert "requests" in error.value.detail
    assert not db.committed


def test_standard_delete_removes_only_unreferenced_pdf(
    tmp_path: Path, monkeypatch
):
    standard = SimpleNamespace(id=1)
    version = SimpleNamespace(
        id=1,
        status=StandardStatus.DRAFT,
        source_document_key="standards/original.pdf",
    )
    pdf_path = tmp_path / "standards" / "original.pdf"
    pdf_path.parent.mkdir()
    pdf_path.write_bytes(b"%PDF-test")
    db = FakeSession(standard=standard, versions=[version])
    monkeypatch.setattr(standard_service.settings, "UPLOAD_DIR", str(tmp_path))

    standard_service.delete_standard(db, standard.id)

    assert db.committed
    assert not pdf_path.exists()


def test_standard_delete_preserves_pdf_still_referenced_elsewhere(
    tmp_path: Path, monkeypatch
):
    standard = SimpleNamespace(id=1)
    version = SimpleNamespace(
        id=1,
        status=StandardStatus.DRAFT,
        source_document_key="standards/shared.pdf",
    )
    pdf_path = tmp_path / "standards" / "shared.pdf"
    pdf_path.parent.mkdir()
    pdf_path.write_bytes(b"%PDF-test")
    db = FakeSession(
        standard=standard,
        versions=[version],
        remaining_version=SimpleNamespace(id=2),
    )
    monkeypatch.setattr(standard_service.settings, "UPLOAD_DIR", str(tmp_path))

    standard_service.delete_standard(db, standard.id)

    assert db.committed
    assert pdf_path.exists()


def test_pdf_path_rejects_symbolic_links(tmp_path: Path, monkeypatch):
    storage = tmp_path / "storage"
    standards = storage / "standards"
    standards.mkdir(parents=True)
    target = standards / "actual.pdf"
    target.write_bytes(b"%PDF-test")
    link = standards / "linked.pdf"
    link.symlink_to(target)
    monkeypatch.setattr(standard_service.settings, "UPLOAD_DIR", str(storage))

    with pytest.raises(HTTPException) as error:
        standard_service._stored_pdf_path("standards/linked.pdf")

    assert error.value.status_code == 500
