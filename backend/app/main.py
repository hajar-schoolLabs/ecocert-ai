"""FastAPI entry point.
Run: uvicorn app.main:app --reload --port 8000
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
# from app.core.database import Base, engine
from app.api.routes import auth, demandes, factories, standards

# The database schema is managed by Alembic only. create_all made the tables
# before the migrations ran, so "alembic upgrade head" then failed with
# "type user_role already exists". The container now runs the migrations at
# startup (see backend/Dockerfile). Kept, commented, for reference:
# # Create tables (dev only - use Alembic in production)
# Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.APP_NAME,
    description="Agentic AI platform for industrial eco-certification",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Always-on routes ───
app.include_router(auth.router, prefix="/api/auth", tags=["Auth"])
app.include_router(factories.router, prefix="/api/factories", tags=["Factories"])
app.include_router(standards.router, prefix="/api/standards", tags=["Standards"])
app.include_router(demandes.router, prefix="/api/demandes", tags=["Demandes"])

# ─── AI routes (only if AI_ENABLED=true) ───
if settings.AI_ENABLED:
    from app.api.routes import agents
    app.include_router(agents.router, prefix="/api/agents", tags=["Agents IA"])


@app.get("/", tags=["Health"])
def health():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "model": settings.OLLAMA_MODEL,
        "ai_enabled": settings.AI_ENABLED,
    }


@app.get("/api/stats", tags=["Health"])
def stats():
    return {"standards": 0, "demandes": 0, "certified": 0}
