"""Test data for the factory frontend.

Creates one admin, one factory user with its factory, and one published standard
with criteria, Agent 1 extracted criteria and required documents. All data is fictional. Safe to run twice.

Run:  docker compose exec backend python -m scripts.seed_dev
"""
import sys
from datetime import datetime, timezone

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.criterion import Criterion
from app.models.enums import DocumentType, StandardStatus, UserRole
from app.models.factory import Factory
from app.models.required_document import RequiredDocument
from app.models.standard import Standard
from app.models.standard_version import StandardVersion
from app.models.user import User

ADMIN = {"name": "Admin Demo", "email": "admin@example.com", "password": "AdminDemo123!"}
FACTORY_USER = {"name": "Factory Demo", "email": "factory@example.com", "password": "FactoryDemo123!"}
FACTORY = {"name": "Atlas Cement Works", "sector": "Cement", "country": "Morocco",
           "address": "Industrial zone, Agadir", "technical_contact": "Plant manager"}

STANDARD = {
    "name": "Gold Eco Label",
    "sector": "Cement",
    "description": "Certification for cement plants with low air pollutant emissions.",
    # code, label, threshold (mg/Nm3, annual average, "<="), weight, blocking
    "criteria": [
        ("NOX", "Nitrogen oxides (NOx)", 500, 25, True),
        ("SO2", "Sulfur dioxide (SO2)", 250, 20, True),
        ("PM10", "Particulate matter (PM10)", 30, 20, False),
        ("PM25", "Fine particles (PM2.5)", 15, 20, False),
        ("CO", "Carbon monoxide (CO)", 800, 15, False),
    ],
    "documents": [
        (DocumentType.EMISSION, True),
        (DocumentType.PERMIT, True),
        (DocumentType.SENSORS, True),
        (DocumentType.INSPECTION, False),
    ],
}

# The version was published without extracted_criteria, so every analysis on it
# failed ("Standard version has no extracted criteria"). Agents 4 and 5 read this
# object (the same shape Agent 1 writes); the limits match the criteria above.
EXTRACTED_CRITERIA = {
    "standard_name": STANDARD["name"],
    "sector": STANDARD["sector"],
    "pollutants": {"NOx": 500.0, "SO2": 250.0, "PM": 30.0},
    "additional_pollutants": {"HCl": None, "HF": None, "TOC": None},
    "permit_required": True,
    "inspection_required": False,
    "additional_requirements": [],
}


def get_or_create_user(db, data: dict, role: UserRole) -> User:
    user = db.query(User).filter(User.email == data["email"]).first()
    if user:
        print(f"Kept existing user {data['email']}")
        return user
    user = User(name=data["name"], email=data["email"],
                password_hash=hash_password(data["password"]), role=role)
    db.add(user)
    db.flush()
    print(f"Created {role.value} {data['email']} / {data['password']}")
    return user


def get_or_create_factory(db, user: User) -> None:
    if db.query(Factory).filter(Factory.user_id == user.id).first():
        return
    db.add(Factory(user_id=user.id, **FACTORY))
    print(f"Created factory {FACTORY['name']}")


def get_or_create_standard(db, admin: User) -> None:
    existing = db.query(Standard).filter(Standard.name == STANDARD["name"]).first()
    if existing:
        print(f"Kept existing standard {STANDARD['name']}")
        # Databases seeded before the fix: give the version its criteria
        for version in existing.versions:
            if not version.extracted_criteria:
                version.extracted_criteria = EXTRACTED_CRITERIA
                print(f"Added the missing extracted criteria to version {version.version_number}")
        return
    standard = Standard(name=STANDARD["name"], description=STANDARD["description"],
                        sector=STANDARD["sector"], created_by=admin.id)
    db.add(standard)
    db.flush()
    version = StandardVersion(standard_id=standard.id, version_number=1,
                              status=StandardStatus.PUBLISHED, validated_by=admin.id,
                              extracted_criteria=EXTRACTED_CRITERIA,
                              published_at=datetime.now(timezone.utc))
    db.add(version)
    db.flush()
    for code, label, threshold, weight, blocking in STANDARD["criteria"]:
        db.add(Criterion(standard_version_id=version.id, code=code, label=label, operator="<=",
                         threshold_value=threshold, unit="mg/Nm3", comparison_basis="Annual average",
                         weight=weight, is_blocking=blocking))
    for document_type, required in STANDARD["documents"]:
        db.add(RequiredDocument(standard_version_id=version.id, document_type=document_type,
                                is_required=required))
    print(f"Created published standard {STANDARD['name']} v1 (id {version.id})")


def main() -> None:
    if settings.APP_ENV == "production":
        sys.exit("This seed is for local development only.")
    db = SessionLocal()
    try:
        admin = get_or_create_user(db, ADMIN, UserRole.ADMIN)
        factory_user = get_or_create_user(db, FACTORY_USER, UserRole.FACTORY)
        get_or_create_factory(db, factory_user)
        get_or_create_standard(db, admin)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    print("Seed finished.")


if __name__ == "__main__":
    main()
