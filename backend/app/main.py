"""FastAPI entry point.
Run: uvicorn app.main:app --reload --port 8000
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
# from app.core.database import Base, engine
# from app.api.routes import agents, applications, auth, demandes, factories, public, standards, admin_applications
# /api/demandes did the same as /api/applications (create, list, read) and the frontend never called it.
from app.api.routes import agents, applications, auth, factories, public, standards, admin_applications
# Admin dashboard statistics (bonus of the spec)
from app.api.routes import admin_stats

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
# /api/standards/published must be registered BEFORE standards.router,
# otherwise "/{standard_id}" catches "published" and answers 422.
app.include_router(applications.standards_router, prefix="/api/standards", tags=["Standards (factory)"])
app.include_router(standards.router, prefix="/api/standards", tags=["Standards"])
app.include_router(applications.applications_router, prefix="/api/applications", tags=["Applications"])
# app.include_router(demandes.router, prefix="/api/demandes", tags=["Demandes"])

app.include_router(agents.router, prefix="/api/agents", tags=["Agents IA"])
app.include_router(public.router, prefix="/api/public", tags=["Public"])
app.include_router(admin_applications.router, prefix="/api/admin/applications", tags=["Admin: applications"])
app.include_router(admin_stats.router, prefix="/api/admin/stats", tags=["Admin: statistics"])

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


