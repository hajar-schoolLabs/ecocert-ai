"""Create an admin account with a strong password.

There is no page or API route that creates an admin, on purpose: registration
always creates FACTORY accounts. Admins are created only with this script.

The email and password come from environment variables, never from the code,
so no password is written in the repository or in the shell history file:

    docker compose exec -e ADMIN_EMAIL=you@example.com -e ADMIN_PASSWORD='...' \
        backend python -m scripts.create_admin

Optional: ADMIN_NAME (default "Administrator").
The password must follow the admin rule: 12 characters minimum, with an upper
case letter, a lower case letter, a digit and a symbol.
Once signed in, the admin can change the password on the "Change password" page.
"""
import os
import sys

from email_validator import EmailNotValidError, validate_email

from app.core.database import SessionLocal
from app.core.security import BCRYPT_MAX_BYTES, hash_password
from app.models.enums import UserRole
from app.models.user import User
from app.services.auth_service import admin_password_problem


def main() -> None:
    name = os.getenv("ADMIN_NAME", "Administrator").strip() or "Administrator"
    email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    password = os.getenv("ADMIN_PASSWORD", "")

    if not email or not password:
        sys.exit("ADMIN_EMAIL and ADMIN_PASSWORD are required (see the top of this file).")
    try:
        validate_email(email, check_deliverability=False)
    except EmailNotValidError as error:
        sys.exit(f"ADMIN_EMAIL is not valid: {error}")
    problem = admin_password_problem(password)
    if problem:
        sys.exit(problem)
    if len(password.encode("utf-8")) > BCRYPT_MAX_BYTES:
        sys.exit("ADMIN_PASSWORD is too long (72 bytes maximum).")

    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            # Never turn a factory account into an admin, never overwrite a password here
            sys.exit(f"An account already exists for {email} (role {existing.role.value}). Nothing changed.")
        db.add(User(name=name, email=email, password_hash=hash_password(password),
                    role=UserRole.ADMIN, is_active=True))
        db.commit()
    finally:
        db.close()
    print(f"Admin created: {email}. The password is not shown again.")


if __name__ == "__main__":
    main()
