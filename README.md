# ecocert-ai
AI-powered industrial eco-certification platform

## Docker commands

The default backend image installs the core dependencies from
`backend/requirements.txt`. This is the recommended image for API and
frontend development because it does not install the optional CrewAI and
Ollama packages.

Start the core project:

```powershell
docker compose up --build -d
```

Start the project with the AI dependencies:

```powershell
docker compose -f docker-compose.yml -f docker-compose.ai.yml up --build -d
```

The AI override changes only the backend build argument to install
`backend/requirements-ai.txt`, which includes the core requirements plus
the Ollama client. It also starts Ollama in Docker and connects the backend to it through the internal `ollama:11434` service address.

Download the configured model into the Ollama container:

```powershell
docker compose -f docker-compose.yml -f docker-compose.ai.yml exec ollama ollama pull mistral:7b
```

Verify the model:

```powershell
docker compose -f docker-compose.yml -f docker-compose.ai.yml exec ollama ollama list
```

### Prototype sensor CSV units

For the prototype sensor CSV files in `test_data/applications`, the `NOx`,
`SO2`, and `PM` columns are expressed in `mg/Nm3`. The caller supplies this
convention explicitly in each sensor column's `SensorColumnMetadata`; the CSV
reader does not infer units and the values are not converted.

If a sensor file explicitly states a different unit, pass that stated unit in
the metadata instead. Agent 3 preserves it and reports a compatibility issue
when it differs from the Agent 2 emission unit; it does not replace the file's
unit or convert the values.

Create the development admin used for manual API testing:

```powershell
docker compose -f docker-compose.yml -f docker-compose.ai.yml exec backend python /scripts/create_admin.py
```

Default credentials are `admin@ecocert.local` and `admin123`. Override them
with `ADMIN_EMAIL` and `ADMIN_PASSWORD` when running the command.

Other useful commands:

```powershell
docker compose ps
docker compose logs -f backend
docker compose down
```
Test the standards api:

```powershell
docker compose exec backend pytest -q tests/test_standards_routes.py
```
# Access the api documentation
http://localhost:8000/docs

## Update (2026-12-07)

- **Close published standard version:** Added the **Close this version** button with confirmation in `frontend/static/js/pages/admin-standard-version-detail.js` and backend tests in `backend/tests/test_close_version.py`.
- **Agent 1 extraction progress:** Added queued task polling (`waitForExtraction`) and a live `waiting` / `running` progress panel with an elapsed timer in `frontend/static/js/pages/admin-standard-version-detail.js`.
- **Admin dashboard:** Added `GET /api/admin/stats` (`backend/app/api/routes/admin_stats.py`), backend tests (`backend/tests/test_admin_stats.py`), and the admin dashboard UI (`frontend/templates/admin/dashboard.html`, `frontend/static/js/pages/admin-dashboard.js`, `frontend/static/css/admin-dashboard.css`).
