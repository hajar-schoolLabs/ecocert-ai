# EcoCert AI

**AI-Powered Industrial Eco-Certification & Environmental Compliance Platform**

<p align="center">
  <img src="frontend\static\images\ecocert-logo-full.png" alt="Project logo" width="150">
</p>

EcoCert AI streamlines and automates the environmental certification lifecycle for industrial facilities. Instead of relying on slow, manual audits of dense regulatory documents, emission declarations, permits, inspection reports, and daily sensor logs, EcoCert AI coordinates a **5-agent AI pipeline** to extract rules, verify consistency, compute transparent compliance scores, and generate auditable PDF certification reports.

![Workflow](workflow.png)
---

## Why EcoCert AI? (Project Value)

- **Automated Regulatory Parsing:** Converts unstructured environmental standard PDFs into structured pollutant thresholds once per standard version, ready for reuse across applications.
- **End-to-End Document & Sensor Cross-Verification:** Cross-checks factory emission declarations against operating permits, inspection reports, and daily sensor CSV logs to detect expirations, missing records, or data inconsistencies.
- **Transparent, Explainable Scoring:** Combines deterministic compliance scoring with per-pollutant gap explanations, point breakdowns, and blocking-criterion flags—eliminating black-box AI decisions.
- **Flexible AI Execution:** Runs fully offline with a local **Mistral 7B** model (via Ollama) for data privacy, or connects to **Groq / OpenAI-compatible APIs** for fast cloud inference.
- **Audit-Ready Reporting & Public Transparency:** Generates downloadable A4 PDF assessment reports for administrators and publishes certified factory rankings on the public portal.

### How the 5-Agent Pipeline Works

1. **Agent 1 — Standards Extraction:** Extracts pollutant limits (`NOx`, `SO2`, `PM`) and mandatory document rules from uploaded certification standard PDFs.
2. **Agent 2 — Emission Extraction:** Extracts declared emission values from factory annual emission reports.
3. **Agent 3 — Verification:** Validates operating permits, inspection reports, and sensor CSV coherence against declared emissions.
4. **Agent 4 — Scoring & Decision:** Computes a deterministic 0–100 score, breakdown, and recommendation (`FAVORABLE`, `CONDITIONAL`, `UNFAVORABLE`).
5. **Agent 5 — Explainable Report:** Produces the narrative synthesis, pollutant-level gap explanations, and downloadable PDF certification report.

---

## How to Run

### Prerequisites

- **Git** and **Docker Desktop** (with at least **8 GB RAM** allocated if running Mistral 7B locally).

### 1. Clone & Configure

```bash
git clone https://github.com/hajar-schoolLabs/ecocert-ai.git
cd ecocert-ai
cp .env.example .env
```

In `.env`, choose your AI mode:

- **Option A — Local AI (Mistral 7B via Ollama):** Keep `AI_ENABLED=true` and `LLM_PROVIDER=ollama`.
- **Option B — Cloud API (Groq / OpenAI-compatible):** Set `AI_ENABLED=true`, `LLM_PROVIDER=openai_compatible`, `LLM_API_KEY=<your-key>`, and `LLM_MODEL=<model-name>`.
- **Option C — Core App Only (No AI):** Set `AI_ENABLED=false`.

### 2. Start the Platform

**With AI (Backend, Frontend, PostgreSQL, Redis, Celery Worker & Ollama):**

```powershell
docker compose -f docker-compose.yml -f docker-compose.ai.yml up --build -d
```

*(First time only, if using local Mistral)* Download the model into Ollama:

```powershell
docker compose -f docker-compose.yml -f docker-compose.ai.yml exec ollama ollama pull mistral:7b
```

**Without AI (Core API & UI only):**

```powershell
docker compose up --build -d
```

Database migrations run automatically when the backend container starts.

### 3. Create an Administrator Account

```powershell
docker compose exec `
  -e ADMIN_NAME="Admin" `
  -e ADMIN_EMAIL="admin@ecocert.local" `
  -e ADMIN_PASSWORD="Strong-Password-123!" `
  backend python -m scripts.create_admin
```

*(Factory accounts can be created directly from the sign-up page on the web interface.)*

### 4. Access the Application

| Service | URL |
| :--- | :--- |
| **Web Frontend (Public & Portals)** | http://localhost:8080 |
| **API Documentation (Swagger UI)** | http://localhost:8000/docs |
| **Database Viewer (Adminer)** | http://localhost:8081 |

### 5. Run Tests

```powershell
docker compose exec backend pytest -q
```

---

## Contributors

This project was built by:

- **Hajar Aafane**
- **Sanaa Assabbane**
- **Rim Bari** 
- **Chaima Ait Ahmed** 