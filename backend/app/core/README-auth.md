# Auth and Users (Part A)

**Owner:** Sanaa (ASSABBANE-SANAA) · **Status:** on `feature/backend-factory-api`, not merged into `dev` yet.

## Functional side

- A factory **creates an account**: one user with the role `FACTORY` and its factory information, saved together.
- Anyone with an account **signs in** and receives a token (JWT).
- A signed-in user can read **their own account** and, for a factory, **read and edit its profile**.
- Passwords are stored as bcrypt hashes. A password longer than 72 bytes is refused (422), at registration and at login.
- The role can never be chosen at registration: it is always `FACTORY`.
- **Forgot password:** on the sign-in page, "Forgot password?" opens `/forgot-password`. The user enters their email and receives a link to `/reset-password`, where they choose a new password (8 characters minimum, confirmed twice). They then go back to sign in.
  - The link works for 30 minutes and only once. Asking for a new link makes the older ones stop working after a reset.
  - The page always gives the same answer, so nobody can find out which emails have an account.
  - An inactive account receives no email.
- **Change password:** a signed-in admin or factory opens "Change password" at the bottom of the sidebar (`/admin/password` or `/factory/password`). They type their current password, then the new one twice. They stay signed in, and the reset links sent before stop working.
- **Admin passwords** need at least 12 characters, with an upper case letter, a lower case letter, a digit and a symbol. The rule applies when an admin is created, changes their password, or uses a reset link. Factory passwords keep the 8-character minimum.
- **Creating an admin:** no page or API route can create one. Registration always gives `FACTORY`. An admin is created only with `backend/scripts/create_admin.py` (see below).

## Technical side

| Endpoint | What it does |
|----------|--------------|
| `POST /api/auth/register` | Creates the user and its factory. 409 if the email exists, 422 if a field is invalid. |
| `POST /api/auth/login` | Form fields `username` (the email) and `password`. Returns `access_token` and `token_type=bearer`. |
| `GET /api/auth/me` | The public profile of the current user: `id`, `name`, `email`, `role`. |
| `POST /api/auth/forgot-password` | Body `{email}`. Always 202 with the same message. Emails a reset link to an active account. |
| `POST /api/auth/reset-password` | Body `{token, password}`. 200 when the password is changed, 400 if the link is invalid, expired or already used, 422 if the password breaks the rules. |
| `POST /api/auth/change-password` | Signed in. Body `{current_password, new_password}`. 400 if the current password is wrong or the new one is the same, 422 if it breaks the rules (the admin rule for admins). |

**Create an admin.** The email and password come from environment variables, so they are never written in the code:

```powershell
docker compose exec -e ADMIN_EMAIL=you@example.com -e ADMIN_PASSWORD='Your-Str0ng-Pass!' -e ADMIN_NAME='Your name' backend python -m scripts.create_admin
```

The script refuses a weak password and an invalid email. It never changes an existing account: no factory can become an admin this way, and no password is overwritten.
| `GET /api/factories/me` | The profile of the current factory. |
| `PUT /api/factories/me` | Replaces the editable profile fields. |

| File | Role |
|------|------|
| `core/security.py` | bcrypt hashing (`BCRYPT_MAX_BYTES = 72`), JWT creation and reading |
| `core/dependencies.py` | `get_current_user`, `require_factory`, `require_admin`, `get_current_factory` |
| `api/routes/auth.py`, `api/routes/factories.py` | The routes above |
| `schemas/auth.py`, `schemas/factory.py` | Request and response models (no password in any response) |
| `services/auth_service.py` | Registration in one transaction, password reset request and reset |
| `core/password_reset.py` | Reset tokens (see below) |
| `services/email_service.py` | Sends emails with the `SMTP_*` and `FROM_EMAIL` settings |
| `tests/conftest.py`, `tests/test_auth.py`, `tests/test_factory_profile.py`, `tests/test_password_reset.py` | Tests on a separate `ecocert_test` database |

**Reset tokens** need no database table and no migration:
- a JWT signed with a key derived from `SECRET_KEY` (`SECRET_KEY + ":password_reset"`), so a reset token can never be used as a login token, and the other way round;
- claims: `uid` (not `sub`), `purpose = password_reset`, `exp` (30 minutes), and `pwd`, a SHA-256 fingerprint of the current password hash. When the password changes, the fingerprint changes, so a used link, or any older one, is refused.

**Emails:**
- the link is `FRONTEND_URL/reset-password?token=...`, where `FRONTEND_URL` is a setting in `core/config.py` (default `http://localhost:8080`);
- without SMTP settings, nothing is sent. With `APP_ENV=development`, the email is written to the backend logs, so the link can be tested with `docker compose logs backend`. In any other environment, the body is never logged;
- the reset page removes the token from the address bar as soon as it is read.

**Not done yet:** a limit on the number of reset requests per email or IP address.

**Frontend pages:** `/forgot-password` and `/reset-password`. Templates: `forgot_password.html` and `reset_password.html`. Scripts: `js/pages/forgot-password.js` and `js/pages/reset-password.js`.

CORS allows `http://localhost:8080` through `CORS_ORIGINS` in `core/config.py`.

### Run the tests

```powershell
docker compose exec backend python -m pytest tests/test_auth.py tests/test_factory_profile.py tests/test_password_reset.py -q
```
