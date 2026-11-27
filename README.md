<div align="center">

<img src="frontend/static/images/ecocert-logo-full.png" alt="EcoCert AI" width="220">

# EcoCert AI

**Agentic AI platform for the environmental certification of industrial plants**

From the publication of a standard to the human decision: five AI agents read the standard,
read the factory documents, cross-check them with the sensor data, score the plant
and write an explainable report. The administrator always takes the final decision.

![Python](https://img.shields.io/badge/Python-3.11-234736?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-3c6751?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-5b8266?logo=postgresql&logoColor=white)
![Celery](https://img.shields.io/badge/Celery-5.4-789e8a?logo=celery&logoColor=white)
![Ollama](https://img.shields.io/badge/Ollama-mistral%3A7b-997857)
![Docker](https://img.shields.io/badge/Docker-Compose-735239?logo=docker&logoColor=white)

</div>

---

## What it does

| Space | Who | Main features |
|-------|-----|---------------|
| **Public site** | Everyone | Published standards, directory of certified factories (search by name, sector, country), **rankings by score** for each standard |
| **Factory space** | Factory accounts | Profile, new request on a published standard, upload of the 4 documents, status timeline, **results in green / orange / red** with the score breakdown |
| **Admin space** | Certifiers | Standards and versions (extract, publish, close), requests, **launch one or several analyses**, visual AI report with the **explanation of each pollutant**, **PDF export**, decision |

**Emails**: confirmation to the factory and notification to the admins when a request is submitted, an email to the admins when an analysis is completed or fails, and an email to the factory when the decision is taken.

## The five agents

| Agent | Role | Output |
|-------|------|--------|
| **1 · Standard** | Reads the standard PDF once per version | Limits per pollutant, permit and inspection rules |
| **2 · Emissions** | Reads the emission report of the factory | Declared values (NOx, SO2, PM...) |
| **3 · Verification** | Reads the permit and the inspection report, compares the declared values with the sensor CSV | Document facts and inconsistencies |
| **4 · Scoring** | Deterministic score, 0-100 (pollutants 40, coherence 20, permit 15, other pollutants 10, inspection 10, history 5) | Score, blocking criteria, proposed decision: **≥ 80 Certified, 60-79 Conditional, < 60 Rejected** |
| **5 · Report** | Writes the summary and the conclusion; the facts and the per-pollutant explanation are copied from Agents 3 and 4 | Explainable report (gap to the limit and points of each pollutant) |

Agents 2 → 5 run in the **Celery worker** (one analysis at a time); Agent 1 runs there too. No analysis starts by itself: the admin launches it.

```mermaid
flowchart LR
    A[Admin: Launch analysis] -->|Redis queue| W[Celery worker]
    W --> A2[Agent 2<br/>Emissions] --> A3[Agent 3<br/>Verification] --> A4[Agent 4<br/>Score] --> A5[Agent 5<br/>Report]
    A5 --> DB[(PostgreSQL)]
    DB --> D{Admin decision}
    D -->|Certified| P[Public directory and rankings]
    D -->|Email| F[Factory]
```

## Quick start

**The full step-by-step guide for the team is [docs/SETUP.md](docs/SETUP.md)**: `.env`, start with or without AI, create the admin and the factory accounts, Adminer, Gmail emails, tests and common problems.

```powershell
Copy-Item .env.example .env

# With the AI agents (Ollama + Celery worker)
docker compose -f docker-compose.yml -f docker-compose.ai.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.ai.yml exec ollama ollama pull mistral:7b

# First admin account (12+ characters, upper, lower, digit, symbol)
docker compose exec -e ADMIN_NAME="Your Name" -e ADMIN_EMAIL="you@example.com" `
  -e ADMIN_PASSWORD='Choose-A-Strong-Pass1!' backend python -m scripts.create_admin
```

| Address | What |
|---------|------|
| http://localhost:8080 | Public site, factory and admin spaces |
| http://localhost:8000/docs | API documentation |
| http://localhost:8081 | Adminer (database viewer) |

Without AI: `docker compose up -d --build` with `AI_ENABLED=false` in `.env`.

## Tests

```powershell
docker compose exec backend python -m pytest -q
```

The tests use their own database (`ecocert_test`) and never touch your data. The LLM is replaced by fakes, so the suite runs without Ollama.

## Test data

| Folder | Content |
|--------|---------|
| `test_data/standards/` | Real IFC EHS guidelines (PDF) to extract with Agent 1 |
| `test_data/applications/` | 5 fictitious factories (Atlas, Beta, Gamma, Delta, Epsilon), each with an emission report, a permit, an inspection report and a sensor CSV; one has an inconsistency |
| `test_data/real/` | Documents of a real cement plant (see its README) |

### Prototype sensor CSV units

For the prototype sensor CSV files in `test_data/applications`, the `NOx`,
`SO2`, and `PM` columns are expressed in `mg/Nm3`. The caller supplies this
convention explicitly in each sensor column's `SensorColumnMetadata`; the CSV
reader does not infer units and the values are not converted.

If a sensor file explicitly states a different unit, pass that stated unit in
the metadata instead. Agent 3 preserves it and reports a compatibility issue
when it differs from the Agent 2 emission unit; it does not replace the file's
unit or convert the values.

## Project structure

```
ecocert-ai/
├── backend/
│   ├── app/
│   │   ├── agents/          # Agents 1-5, prompts, output schemas
│   │   ├── api/routes/      # REST API (auth, standards, applications, admin, agents, public)
│   │   ├── models/          # SQLAlchemy tables
│   │   ├── orchestrator/    # Workflow run by the worker
│   │   ├── services/        # Business rules, emails, PDF report, storage
│   │   └── workers/         # Celery app and tasks (analysis, Agent 1 extraction)
│   ├── migrations/          # Alembic (run at start-up)
│   ├── scripts/             # create_admin, seed_dev
│   └── tests/
├── frontend/                # FastAPI + Jinja: public site, factory and admin spaces
├── docs/                    # SETUP guide, database notes, UML diagrams
├── test_data/
├── docker-compose.yml       # db, redis, backend, frontend, adminer
└── docker-compose.ai.yml    # + ollama, worker, AI image
```

## Design documents

| Diagram | |
|---------|--|
| Use cases | [docs/uml/1-use-case-diagram.png](docs/uml/1-use-case-diagram.png) |
| Classes | [docs/uml/2-class-diagram.png](docs/uml/2-class-diagram.png) |
| Sequence of the workflow | [docs/uml/3-sequence-diagram-workflow.png](docs/uml/3-sequence-diagram-workflow.png) |
| States of a request | [docs/uml/4-state-diagram-application.png](docs/uml/4-state-diagram-application.png) |
| Architecture | [docs/uml/5-architecture-diagram.png](docs/uml/5-architecture-diagram.png) |
| Agents workflow | [docs/uml/6-agents-workflow-diagram.png](docs/uml/6-agents-workflow-diagram.png) |

The Mermaid sources are in `docs/uml/mermaid/`.

## Team

University project, data science module, 2026: Hajar, Rim, Chaimaa and Sanaa.
