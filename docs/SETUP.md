# Team setup guide: run EcoCert AI and create the users

*For Hajar, Rim and Chaimaa. Branch `feature/agent-4-with-dev`. Commands are for **PowerShell** on Windows, from the `ecocert-ai` folder.*

## Functional side

After these steps you have, on your own PC:

| Page | Address | Who |
|------|---------|-----|
| Public site | http://localhost:8080 | everyone |
| Factory space | http://localhost:8080/factory/dashboard | factory accounts |
| Admin space | http://localhost:8080/admin | admin accounts |
| API documentation | http://localhost:8000/docs | developers |
| Database viewer (Adminer) | http://localhost:8081 | developers |

There are two kinds of accounts:

- **Admin**: there is no sign-up page for admins, on purpose. You create one with a script (step 5.1).
- **Factory**: created from the sign-up page (step 5.2). Each factory account gets its factory profile.

Your database is your own: users and requests you create stay on your PC and are not shared with the team.

## Technical side

### 1. What you need

- **Git**
- **Docker Desktop** running. For the AI agents: Settings → Resources → Memory **8 GB** (mistral needs about 5 GB).
- About **10 GB** of free disk space with the AI (the mistral model is 4.4 GB).

### 2. Get the code

```powershell
git fetch origin
git checkout feature/agent-4-with-dev
git pull
```

### 3. Create your `.env`

```powershell
Copy-Item .env.example .env
```

Then open `.env` and choose one line:

- **With the AI agents** (recommended): keep `AI_ENABLED=true`. Always start with the AI compose file (step 4B): it sets the Ollama address for you.
- **Without the AI agents** (faster, no mistral): set `AI_ENABLED=false`.

> Do not start with plain `docker compose up` while `AI_ENABLED=true`: the backend would then call `OLLAMA_HOST=http://localhost:11434`, which inside Docker is the backend container itself. That is the error *"Failed to connect to Ollama"*.

### 4. Start the application

**A. Without AI** (`AI_ENABLED=false`): pages, accounts, requests, documents. The analysis button answers that AI is disabled.

```powershell
docker compose up -d --build
```

**B. With AI** (`AI_ENABLED=true`): adds Ollama and the Celery worker that runs Agents 2 → 5.

```powershell
docker compose -f docker-compose.yml -f docker-compose.ai.yml up -d --build
# first time only: download the model (about 4.4 GB)
docker compose -f docker-compose.yml -f docker-compose.ai.yml exec ollama ollama pull mistral:7b
```

The first build takes several minutes. The database migrations run by themselves when the backend starts.

**Check that everything is up:**

```powershell
docker compose -f docker-compose.yml -f docker-compose.ai.yml ps
```

You should see `ecocert_backend`, `ecocert_frontend`, `ecocert_db (healthy)`, `ecocert_redis (healthy)`, and with AI also `ecocert_ollama (healthy)` and `ecocert_worker`.

```powershell
# with AI: these 2 lines must show http://ollama:11434 and mistral:7b
docker compose -f docker-compose.yml -f docker-compose.ai.yml exec backend printenv OLLAMA_HOST
docker compose -f docker-compose.yml -f docker-compose.ai.yml exec ollama ollama list
```

> Tip: to avoid typing both file names every time, set them once per PowerShell window:
> `$env:COMPOSE_FILE = "docker-compose.yml;docker-compose.ai.yml"` — then `docker compose ps`, `docker compose logs`... use both files.

### 5. Create the users in your database

#### 5.1 Admin account (script)

Use **`backend/scripts/create_admin.py`**. Choose your own email and password. The password must have **12 characters minimum, an upper case letter, a lower case letter, a digit and a symbol**.

```powershell
docker compose exec `
  -e ADMIN_NAME="Hajar Admin" `
  -e ADMIN_EMAIL="hajar.admin@ecocert.local" `
  -e ADMIN_PASSWORD='Choose-A-Strong-Pass1!' `
  backend python -m scripts.create_admin
```

Expected answer: `Admin created: hajar.admin@ecocert.local. The password is not shown again.`
Then sign in at http://localhost:8080/login.

- The script never changes an existing account: if the email is already used, it stops and changes nothing.
- Do **not** use the old `scripts/create_admin.py` (repository root): its default password is `admin123` and it prints the password.
- Forgot the admin password? Sign in is not possible, so create a second admin with another email, or change it from the "Change password" page while you are still signed in.

#### 5.2 Factory account (sign-up page)

Open http://localhost:8080/register and fill in the form: your name, email, password (8 characters minimum) and the factory (name, sector, country...). You are signed in as a factory.

The same with the API, if you prefer a command:

```powershell
$body = @{
  name     = "Rim Factory"
  email    = "rim.factory@ecocert.local"
  password = "FactoryPass1!"
  factory  = @{ name = "Atlas Cement Works"; sector = "Cement"; country = "Morocco" }
} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/auth/register -ContentType "application/json" -Body $body
```

#### 5.3 See the users of your database

```powershell
docker compose exec db psql -U ecocert -d ecocert -c "select id, name, email, role, is_active from users order by id;"
```

#### 5.4 Open the database with Adminer

Open http://localhost:8081 and fill in:

| Field | Value |
|-------|-------|
| System | **PostgreSQL** (MySQL is selected by default) |
| Server | `db` (not `localhost`) |
| Username | `ecocert` |
| Password | `ecocert_dev_password` |
| Database | `ecocert` (the tests use `ecocert_test`) |

If you changed `POSTGRES_USER`, `POSTGRES_PASSWORD` or `POSTGRES_DB` in your `.env`, use your values.

#### 5.5 Optional: demo data

```powershell
docker compose exec backend python -m scripts.seed_dev
```

It creates `admin@example.com`, `factory@example.com` and a **fictional** standard "Gold Eco Label". The passwords are printed by the script. Use it only for a quick demo: the fictional standard is not a real one, and the team decided to test with real standards.

#### 5.6 Optional: receive the emails in your Gmail

Without this step, no email leaves your PC: the reset link and the notifications (request submitted, decision) are only written to the backend logs:

```powershell
docker compose logs backend | Select-String "email not sent" -Context 0,8
```

To receive them in your real Gmail inbox:

1. Turn on **2-Step Verification**: https://myaccount.google.com/security
2. Create an **app password**: https://myaccount.google.com/apppasswords (name it `EcoCert`). Google shows 16 letters. Your normal Gmail password does **not** work here.
3. In your `.env` (step 3), fill the email block. Write the 16 letters **without spaces**, and use the same Gmail address for `SMTP_USER` and `FROM_EMAIL`:

   ```
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=587
   SMTP_USER=your.address@gmail.com
   SMTP_PASSWORD=abcdefghijklmnop
   FROM_EMAIL=your.address@gmail.com
   ```

4. Recreate the backend so it reads the new `.env` (`restart` is not enough):

   ```powershell
   docker compose -f docker-compose.yml -f docker-compose.ai.yml up -d backend
   ```

5. Test: http://localhost:8080/forgot-password with the email of one of your accounts. The email arrives in 1-2 minutes; check **Spam** too.

| Log line | Fix |
|----------|-----|
| `SMTPAuthenticationError` | Wrong app password, or spaces left in it |
| `email not sent: SMTP not configured` | The backend was not recreated (step 4), or `SMTP_USER` / `FROM_EMAIL` is empty |

> `.env` now holds a real password: **never commit it** (it is in `.gitignore`; stage files one by one, never `git add .`). The emails go to the address of the account in **your** database, so use a real address when you create the account you test with.

### 6. Test the full flow

| Step | Who | Where | Files |
|------|-----|-------|-------|
| 1. Create a standard and upload its PDF | Admin | Admin → Standards | `test_data/standards/2022-cement-lime-manufacturing-ehs-guidelines-en.pdf` |
| 2. Extract criteria (Agent 1, about 8 min) | Admin | standard version → Extract criteria | needs AI |
| 3. Check the limits, then publish | Admin | standard version → Publish | |
| 4. Create a request on this standard | Factory | Factory → New request | |
| 5. Upload the 4 documents, then submit | Factory | request page | `test_data/applications/atlas_cement_*` (the sensor logs must be the **.csv**) |
| 6. Launch the analysis (Agents 2 → 5, about 10 min) | Admin | Admin → Requests → Launch analysis | needs AI |
| 7. Read the report and take the decision | Admin | same page | |
| 8. If certified: the factory appears on the public site | everyone | http://localhost:8080/usines | |

Real documents of a real cement plant are in `test_data/real/` (see its README).

### 7. Run the tests

```powershell
docker compose exec backend python -m pytest -q
```

The tests use their own database (`ecocert_test`): your data is not touched. Expected: all tests pass (295 on 2026-11-23).

### 8. Useful commands

With AI, the `worker` and `ollama` services exist only in `docker-compose.ai.yml`, so name both files (or set `$env:COMPOSE_FILE` as in the tip of step 4). Otherwise Docker answers `no such service: worker`.

```powershell
$env:COMPOSE_FILE = "docker-compose.yml;docker-compose.ai.yml"   # once per PowerShell window

docker compose logs -f backend        # API errors
docker compose logs backend | Select-String "email not sent" -Context 0,8   # notification emails (without SMTP)
docker compose logs -f worker         # analysis progress
docker compose restart backend worker # after a code change in the backend or the agents
docker compose down                   # stop (your data is kept)
```

**Reset your database (deletes all your users and requests):**

```powershell
$env:COMPOSE_FILE = "docker-compose.yml;docker-compose.ai.yml"
docker compose down -v
docker compose up -d --build
docker compose exec ollama ollama pull mistral:7b
```

`-v` also deletes the Ollama volume, which is why `mistral:7b` is pulled again. Then create your users again (step 5).

### 9. Common problems

| Message | Cause | Fix |
|---------|-------|-----|
| `Failed to connect to Ollama` | Started without the AI compose file while `AI_ENABLED=true` | Step 4B, then check `OLLAMA_HOST` |
| `AI features are disabled` | `AI_ENABLED=false` | Set it to `true` in `.env` and use step 4B |
| `ecocert_ollama` stops by itself | Not enough memory for mistral | Docker Desktop → Resources → 8 GB |
| Worker log: `VersionMismatch ... redis-py` | Old image built before `kombu==5.4.2` | `docker compose -f docker-compose.yml -f docker-compose.ai.yml up -d --build` |
| `port is already allocated` (5432, 8000, 8080) | Another program or an old container uses the port | Stop it, or `docker compose down` in the other project |
| Analysis stays "in progress" | The worker is not running | With `$env:COMPOSE_FILE` set: `docker compose logs worker`, then `docker compose restart worker` |
| `no such service: worker` | Command run with `docker-compose.yml` only | Set `$env:COMPOSE_FILE` (step 4 tip) or name both files |
| No email received | No SMTP settings in `.env`: emails are only written to the backend logs | Read them with the `Select-String` line of step 8, or fill `SMTP_*` and `FROM_EMAIL` (Mailtrap, see README 10) |
| Sign-in refused | Wrong password, or account created in another database | Step 5.3 to see your users |
