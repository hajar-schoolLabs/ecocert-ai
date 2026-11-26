"""seed_dev must create a standard that can really be analysed."""
from app.models.standard import Standard
from app.models.standard_version import StandardVersion
from scripts import seed_dev


def seeded_version(db):
    return (db.query(StandardVersion).join(Standard)
            .filter(Standard.name == seed_dev.STANDARD["name"]).one())


def test_the_seeded_version_has_agent_1_criteria(db_session, admin):
    seed_dev.get_or_create_standard(db_session, admin)
    db_session.commit()
    criteria = seeded_version(db_session).extracted_criteria
    assert criteria["pollutants"] == {"NOx": 500.0, "SO2": 250.0, "PM": 30.0}
    assert criteria["permit_required"] is True


def test_running_it_again_fills_an_old_version_without_criteria(db_session, admin):
    seed_dev.get_or_create_standard(db_session, admin)
    db_session.commit()
    version = seeded_version(db_session)
    version.extracted_criteria = None  # a database seeded before the fix
    db_session.commit()

    seed_dev.get_or_create_standard(db_session, admin)
    db_session.commit()
    db_session.expire_all()
    assert seeded_version(db_session).extracted_criteria == seed_dev.EXTRACTED_CRITERIA
