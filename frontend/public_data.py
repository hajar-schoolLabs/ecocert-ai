"""Accès aux données du site public.

Deux modes, choisis par la variable d'environnement USE_MOCK :
- USE_MOCK=true  : données de démonstration FICTIVES (par défaut, tant que l'API n'est pas prête)
- USE_MOCK=false : appelle les routes PUBLIQUES du backend (API_URL), sans connexion :
      GET /api/public/standards
      GET /api/public/factories?q=&sector=&country=
      GET /api/public/factories/{id}
  (backend/app/api/routes/public.py ; elles ne renvoient que les normes publiées
   et les usines dont la décision est GRANTED ou CONDITIONAL, non expirée)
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
        "sector": "Cement",
        "description": "Most demanding level for cement plants: very low air emissions.",
        "thresholds": {"NOx": 600, "SO2": 400, "PM": 50},
        "required_documents": ["EMISSION", "PERMIT", "SENSORS", "INSPECTION"],
    },
    {
        "id": 2,
        "label_name": "Silver Eco Label",
        "sector": "Steel",
        "description": "Intermediate standard for steelmaking, with thresholds adapted to the sector.",
        "thresholds": {"NOx": 800, "SO2": 500, "PM": 80},
        "required_documents": ["EMISSION", "PERMIT", "SENSORS", "INSPECTION"],
    },
    {
        "id": 3,
        "label_name": "Green Energy Label",
        "sector": "Energy",
        "description": "Standard for power plants and energy production units.",
        "thresholds": {"NOx": 450, "SO2": 300, "PM": 30},
        "required_documents": ["EMISSION", "PERMIT", "SENSORS", "INSPECTION"],
    },
]

MOCK_FACTORIES = [
    {"id": 1, "factory_name": "Atlas Green Cement Plant (demo)", "sector": "Cement", "country": "Morocco", "standard": "Gold Eco Label", "global_score": 92, "awarded_at": "2026-09-18"},
    {"id": 2, "factory_name": "Clean Ocean Steelworks (demo)", "sector": "Steel", "country": "Morocco", "standard": "Silver Eco Label", "global_score": 81, "awarded_at": "2026-09-02"},
    {"id": 3, "factory_name": "Horizon Solar Plant (demo)", "sector": "Energy", "country": "Spain", "standard": "Green Energy Label", "global_score": 95, "awarded_at": "2026-10-05"},
    {"id": 4, "factory_name": "Southern Cement Plant (demo)", "sector": "Cement", "country": "Tunisia", "standard": "Gold Eco Label", "global_score": 88, "awarded_at": "2026-08-21"},
    {"id": 5, "factory_name": "North-East Forges (demo)", "sector": "Steel", "country": "France", "standard": "Silver Eco Label", "global_score": 77, "awarded_at": "2026-07-14"},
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
        raise ApiError(f"API error {response.status_code}")
    return response.json()


def _sector(value) -> str:
    """Le secteur est un texte libre en base (« cement ») : on l'affiche avec une majuscule."""
    return str(value or "").strip().capitalize()


def _standard(row: dict) -> dict:
    """Format de l'API -> format des gabarits (tolère des clés absentes)."""
    docs = row.get("required_documents") or []
    return {
        **row,
        "label_name": row.get("label_name") or row.get("name") or "",
        "sector": _sector(row.get("sector")),
        "thresholds": row.get("thresholds") or {},
        "required_documents": [d["document_type"] if isinstance(d, dict) else d for d in docs],
    }


def _factory(row: dict) -> dict:
    return {**row, "sector": _sector(row.get("sector"))}


async def list_standards() -> list[dict]:
    if USE_MOCK:
        return MOCK_STANDARDS
    return [_standard(r) for r in await _get("/api/public/standards")]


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
    rows = await _get("/api/public/factories", {"q": q.strip(), "sector": sector, "country": country})
    return [_factory(r) for r in rows]


async def list_rankings() -> list[dict]:
    """Certified factories ranked by score, one group per standard (GET /api/public/rankings)."""
    if USE_MOCK:
        groups: dict[str, list] = {}
        for f in MOCK_FACTORIES:
            groups.setdefault(f["standard"], []).append(dict(f))
        rankings = []
        for standard, rows in sorted(groups.items()):
            rows.sort(key=lambda r: -r["global_score"])
            for rank, row in enumerate(rows, start=1):
                row["rank"] = rank
            scores = [r["global_score"] for r in rows]
            rankings.append({"standard": standard, "factory_count": len(rows), "best_score": max(scores),
                              "average_score": round(sum(scores) / len(scores), 2), "factories": rows})
        return rankings
    groups = await _get("/api/public/rankings")
    return [{**g, "factories": [_factory(r) for r in g["factories"]]} for g in groups]


async def get_factory(factory_id: int) -> dict:
    if USE_MOCK:
        for f in MOCK_FACTORIES:
            if f["id"] == factory_id:
                return f
        raise NotFound(str(factory_id))
    return _factory(await _get(f"/api/public/factories/{factory_id}"))
