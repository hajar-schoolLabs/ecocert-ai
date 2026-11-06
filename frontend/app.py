"""Point d'entrée du frontend (port 8080).

Sert les fichiers statiques (static/) et rend les gabarits Jinja2 (templates/).
Les coéquipiers ajoutent leurs routes (espace usine, espace admin) avec
`app.include_router(...)`, comme pour le site public.
"""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from public_routes import render
from public_routes import router as public_router

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="EcoCert – frontend")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
app.include_router(public_router)


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException) -> HTMLResponse:
    if exc.status_code == 404:
        return render(request, "public/404.html", status_code=404, active="")
    return HTMLResponse(str(exc.detail), status_code=exc.status_code)
