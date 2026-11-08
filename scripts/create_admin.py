"""Create a development admin user for manual API testing."""
import os
import sys
from pathlib import Path

backend_path = Path("/app")
if backend_path.exists():
    sys.path.insert(0, str(backend_path))

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.enums import UserRole
from app.models.user import User


def create_admin(email: str = "admin@ecocert.local", password: str = "admin123"):
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            print(f"Admin already exists: {email}")
            return
        admin = User(
            name="Super Admin",
            email=email,
            password_hash=hash_password(password),
            role=UserRole.ADMIN,
            is_active=True,
        )
        db.add(admin)
        db.commit()
        print(f"Admin created successfully: {email} / {password}")
    finally:
        db.close()


if __name__ == "__main__":
    email = os.getenv("ADMIN_EMAIL", "admin@ecocert.local")
    password = os.getenv("ADMIN_PASSWORD", "admin123")
    create_admin(email, password)