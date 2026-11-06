"""Accès aux données du site public.

Deux modes, choisis par la variable d'environnement USE_MOCK :
- USE_MOCK=true  : données de démonstration FICTIVES (par défaut, tant que l'API n'est pas prête)
- USE_MOCK=false : appelle l'API FastAPI du backend (API_URL)
"""

import os

import httpx

API_URL = os.getenv("API_URL", "http://backend:8000")
USE_MOCK = os.getenv("USE_MOCK", "true").lower() == "true"


class ApiError(Exception):
    """L'API est injoignable ou a répondu par une erreur."""


class NotFound(Exception):
    """La ressource demandée n'existe pas."""


# --------------------------------------------------------------------------
# Données de démonstration (noms d'usines inventés)
# --------------------------------------------------------------------------
MOCK_STANDARDS = [
    {
        "id": 1,
        "label_name": "Gold Eco Label",
        "sector": "Ciment",
        "description": "Niveau le plus exigeant pour les cimenteries : émissions atmosphériques très faibles.",
        "thresholds": {"NOx": 600, "SO2": 400, "PM": 50},
        "required_documents": ["rapport_emission", "permis", "capteurs", "inspection"],
    },
    {
        "id": 2,
        "label_name": "Silver Eco Label",
        "sector": "Acier",
        "description": "Standard intermédiaire pour la sidérurgie, avec seuils adaptés au secteur.",
        "thresholds": {"NOx": 800, "SO2": 500, "PM": 80},
        "required_documents": ["rapport_emission", "permis", "capteurs", "inspection"],
    },
    {
        "id": 3,
        "label_name": "Green Energy Label",
        "sector": "Énergie",
        "description": "Standard pour les centrales et unités de production d'énergie.",
        "thresholds": {"NOx": 450, "SO2": 300, "PM": 30},
        "required_documents": ["rapport_emission", "permis", "capteurs", "inspection"],
    },
]

MOCK_FACTORIES = [
    {"id": 1, "factory_name": "Cimenterie Atlas Verte (démo)", "sector": "Ciment", "country": "Maroc", "standard": "Gold Eco Label", "global_score": 92, "awarded_at": "2026-09-18"},
    {"id": 2, "factory_name": "Aciérie Océan Propre (démo)", "sector": "Acier", "country": "Maroc", "standard": "Silver Eco Label", "global_score": 81, "awarded_at": "2026-09-02"},
    {"id": 3, "factory_name": "Centrale Solaire Horizon (démo)", "sector": "Énergie", "country": "Espagne", "standard": "Green Energy Label", "global_score": 95, "awarded_at": "2026-10-05"},
    {"id": 4, "factory_name": "Cimenterie du Sud (démo)", "sector": "Ciment", "country": "Tunisie", "standard": "Gold Eco Label", "global_score": 88, "awarded_at": "2026-08-21"},
    {"id": 5, "factory_name": "Forges Nord-Est (démo)", "sector": "Acier", "country": "France", "standard": "Silver Eco Label", "global_score": 77, "awarded_at": "2026-07-14"},
]


# --------------------------------------------------------------------------
# Appels à l'API du backend
# --------------------------------------------------------------------------
async def _get(path: str, params: dict | None = None):
    clean = {k: v for k, v in (params or {}).items() if v}
    try:
        async with httpx.AsyncClient(base_url=API_URL, timeout=5.0) as client:
            response = await client.get(path, params=clean)
    except httpx.HTTPError as exc:
        raise ApiError(str(exc)) from exc
    if response.status_code == 404:
        raise NotFound(path)
    if response.status_code >= 400:
        raise ApiError(f"Erreur API {response.status_code}")
    return response.json()


async def list_standards() -> list[dict]:
    if USE_MOCK:
        return MOCK_STANDARDS
    return await _get("/api/public/standards")


async def list_factories(q: str = "", sector: str = "", country: str = "") -> list[dict]:
    if USE_MOCK:
        q = q.strip().lower()
        return [
            f
            for f in MOCK_FACTORIES
            if (not q or q in f["factory_name"].lower())
            and (not sector or f["sector"] == sector)
            and (not country or f["country"] == country)
        ]
    return await _get("/api/public/factories", {"q": q.strip(), "sector": sector, "country": country})


async def get_factory(factory_id: int) -> dict:
    if USE_MOCK:
        for f in MOCK_FACTORIES:
            if f["id"] == factory_id:
                return f
        raise NotFound(str(factory_id))
    return await _get(f"/api/public/factories/{factory_id}")
