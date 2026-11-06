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
CrewAI, CrewAI Tools, and the Ollama client.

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