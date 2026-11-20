# Auth and Users (Part A)

**Owner:** Sanaa (ASSABBANE-SANAA) · **Status:** on `feature/backend-factory-api`, not merged into `dev` yet.

## Functional side

- A factory **creates an account**: one user with the role `FACTORY` and its factory information, saved together.
- Anyone with an account **signs in** and receives a token (JWT).
- A signed-in user can read **their own account** and, for a factory, **read and edit its profile**.
- Passwords are stored as bcrypt hashes. A password longer than 72 bytes is refused (422), at registration and at login.
- The role can never be chosen at registration: it is always `FACTORY`.

## Technical side

| Endpoint | What it does |
|----------|--------------|
| `POST /api/auth/register` | Creates the user and its factory. 409 if the email exists, 422 if a field is invalid. |
| `POST /api/auth/login` | Form fields `username` (the email) and `password`. Returns `access_token` and `token_type=bearer`. |
| `GET /api/auth/me` | The current user, without the password hash. |
| `GET /api/factories/me` | The profile of the current factory. |
| `PUT /api/factories/me` | Replaces the editable profile fields. |

| File | Role |
|------|------|
| `core/security.py` | bcrypt hashing (`BCRYPT_MAX_BYTES = 72`), JWT creation and reading |
| `core/dependencies.py` | `get_current_user`, `require_factory`, `require_admin`, `get_current_factory` |
| `api/routes/auth.py`, `api/routes/factories.py` | The routes above |
| `schemas/auth.py`, `schemas/factory.py` | Request and response models (no password in any response) |
| `services/auth_service.py` | Registration in one transaction |
| `tests/conftest.py`, `tests/test_auth.py`, `tests/test_factory_profile.py` | 22 tests on a separate `ecocert_test` database |

CORS allows `http://localhost:8080` through `CORS_ORIGINS` in `core/config.py`.

### Run the tests

```powershell
docker compose exec backend python -m pytest tests/test_auth.py tests/test_factory_profile.py -q
```
