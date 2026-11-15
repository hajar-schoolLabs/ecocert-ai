"""EcoCert AI frontend serving public and authenticated factory pages.

Public routes are provided by the public-site router. Factory routes render the
authenticated application shell; browser scripts load business data from the API.
"""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from public_routes import render as render_public
from public_routes import router as public_router

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="EcoCert AI - Frontend", docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
app.include_router(public_router)

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def render_factory(
    request: Request, template: str, page_title: str, **context
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        template,
        {"page_title": page_title, **context},
    )


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException) -> HTMLResponse:
    if exc.status_code == 404:
        return render_public(request, "public/404.html", status_code=404, active="")
    return HTMLResponse(str(exc.detail), status_code=exc.status_code)


@app.get("/login", response_class=HTMLResponse)
async def login(request: Request):
    return render_factory(request, "login.html", "Sign in")


@app.get("/register", response_class=HTMLResponse)
async def register(request: Request):
    return render_factory(
        request,
        "register.html",
        "Create an account",
        card_class="auth-card-wide",
    )


@app.get("/factory/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    return render_factory(
        request, "factory/dashboard.html", "Dashboard", active_page="dashboard"
    )


@app.get("/factory/profile", response_class=HTMLResponse)
async def profile(request: Request):
    return render_factory(
        request, "factory/profile.html", "Factory profile", active_page="profile"
    )


@app.get("/factory/requests", response_class=HTMLResponse)
async def requests_list(request: Request):
    return render_factory(
        request, "factory/requests.html", "My requests", active_page="requests"
    )


# Declared before /factory/requests/{request_id} so "new" is never read as an id.
@app.get("/factory/requests/new", response_class=HTMLResponse)
async def request_new(request: Request):
    return render_factory(
        request,
        "factory/request_new.html",
        "New request",
        active_page="new_request",
    )


@app.get("/factory/requests/{request_id}/edit", response_class=HTMLResponse)
async def request_edit(request: Request, request_id: int):
    """Same page as "New request", used to change the standard of an existing request."""
    return render_factory(
        request,
        "factory/request_new.html",
        "Edit request",
        active_page="requests",
        edit_request_id=request_id,
    )


@app.get("/factory/requests/{request_id}", response_class=HTMLResponse)
async def request_detail(request: Request, request_id: int):
    return render_factory(
        request,
        "factory/request_detail.html",
        "Request details",
        active_page="requests",
        request_id=request_id,
    )
