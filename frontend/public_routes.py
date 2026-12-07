"""Routes du site PUBLIC (accueil, standards, annuaire des usines certifiÃ©es).

Ce module est un APIRouter autonome : il peut Ãªtre inclus dans n'importe quelle
application FastAPI avec `app.include_router(public_router)`.
Les gabarits Jinja2 sont dans templates/public/.
"""

import os
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

import public_data as data

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

# Types de documents = enum DocumentType du backend.
DOCUMENT_LABELS = {
    "EMISSION": "Emissions report",
    "PERMIT": "Operating permit",
    "SENSORS": "Sensor data",
    "INSPECTION": "Inspection report",
}


def date_en(value: str) -> str:
    """'2026-09-18' -> '18 September 2026'."""
    try:
        year, month, day = str(value)[:10].split("-")
        return f"{int(day)} {MONTHS[int(month) - 1]} {year}"
    except (ValueError, IndexError):
        return str(value)


templates.env.filters["date_en"] = date_en
templates.env.globals["DOCUMENT_LABELS"] = DOCUMENT_LABELS
""" templates.env.globals["THRESHOLD_UNIT"] = "mg/NmÂ³"  # Ã  confirmer avec l'enseignant
 """
templates.env.globals["THRESHOLD_UNIT"] = "mg/Nm\u00b3"  # to confirm with the teacher
templates.env.globals["USE_MOCK"] = data.USE_MOCK
templates.env.globals["APP_URL"] = "/login"  # espace connecté : la page de connexion redirige selon le rôle
# API address for the browser: the header checks if the visitor is already signed in
templates.env.globals["BROWSER_API_URL"] = os.getenv("BROWSER_API_URL", "http://localhost:8000")
router = APIRouter()


def render(request: Request, name: str, status_code: int = 200, **context) -> HTMLResponse:
    return templates.TemplateResponse(request, name, context, status_code=status_code)


@router.get("/", response_class=HTMLResponse)
async def home(request: Request):
    error = False
    standards, factories = [], []
    try:
        standards = await data.list_standards()
        factories = await data.list_factories()
    except data.ApiError:
        error = True
    return render(
        request,
        "public/home.html",
        active="home",
        nb_standards=None if error else len(standards),
        nb_factories=None if error else len(factories),
        error=error,
    )


@router.get("/standards", response_class=HTMLResponse)
async def standards_page(request: Request):
    error = False
    standards = []
    try:
        standards = await data.list_standards()
    except data.ApiError:
        error = True
    return render(request, "public/standards.html", active="standards", standards=standards, error=error)


@router.get("/usines", response_class=HTMLResponse)
async def factories_page(request: Request, q: str = "", sector: str = "", country: str = ""):
    error = False
    factories, all_factories = [], []
    try:
        all_factories = await data.list_factories()  # sert aux listes dÃ©roulantes
        factories = await data.list_factories(q, sector, country)
    except data.ApiError:
        error = True
    return render(
        request,
        "public/factories.html",
        active="factories",
        factories=factories,
        sectors=sorted({f["sector"] for f in all_factories}),
        countries=sorted({f["country"] for f in all_factories}),
        q=q,
        sector=sector,
        country=country,
        error=error,
    )


@router.get("/rankings", response_class=HTMLResponse)
async def rankings_page(request: Request):
    error = False
    rankings = []
    try:
        rankings = await data.list_rankings()
    except (data.ApiError, data.NotFound):  # NotFound: a backend without the rankings route
        error = True
    return render(request, "public/rankings.html", active="rankings", rankings=rankings, error=error)


@router.get("/usines/{factory_id}", response_class=HTMLResponse)
async def factory_detail(request: Request, factory_id: int):
    try:
        factory = await data.get_factory(factory_id)
    except data.NotFound:
        return render(request, "public/404.html", status_code=404, active="")
    except data.ApiError:
        return render(request, "public/factory_detail.html", active="factories", factory=None, error=True)
    return render(request, "public/factory_detail.html", active="factories", factory=factory, error=False)



