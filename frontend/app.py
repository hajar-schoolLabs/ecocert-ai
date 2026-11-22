"""EcoCert AI frontend serving public and authenticated factory pages.

Public routes are provided by the public-site router. Factory routes render the
authenticated application shell; browser scripts load business data from the API.
"""

import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from public_routes import render as render_public
from public_routes import router as public_router

BASE_DIR = Path(__file__).resolve().parent
BROWSER_API_URL = os.getenv("BROWSER_API_URL", "http://localhost:8000")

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
        {"page_title": page_title, "browser_api_url": BROWSER_API_URL, **context},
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


@app.get("/forgot-password", response_class=HTMLResponse)
async def forgot_password(request: Request):
    return render_factory(request, "forgot_password.html", "Forgot password")


@app.get("/reset-password", response_class=HTMLResponse)
async def reset_password(request: Request):
    """Opened from the emailed link; the token is read by the page script."""
    return render_factory(request, "reset_password.html", "Reset password")


FACTORY_PASSWORD_RULE = "At least 8 characters."
ADMIN_PASSWORD_RULE = (
    "At least 12 characters, with an upper case letter, a lower case letter, a digit and a symbol."
)


@app.get("/admin/password", response_class=HTMLResponse)
async def admin_password(request: Request):
    return render_factory(
        request, "admin/password.html", "Change password",
        active_page="password", password_rule=ADMIN_PASSWORD_RULE,
    )


@app.get("/factory/password", response_class=HTMLResponse)
async def factory_password(request: Request):
    return render_factory(
        request, "factory/password.html", "Change password",
        active_page="password", password_rule=FACTORY_PASSWORD_RULE,
    )


@app.get("/admin", include_in_schema=False)
async def admin_root():
    return RedirectResponse(url="/admin/dashboard", status_code=303)


@app.get("/admin/dashboard", response_class=HTMLResponse)
async def admin_dashboard(request: Request):
    return render_factory(
        request,
        "admin/dashboard.html",
        "Dashboard",
        active_page="admin_dashboard",
    )


@app.get("/admin/standards", response_class=HTMLResponse)
async def admin_standards(request: Request):
    return render_factory(
        request,
        "admin/standards.html",
        "Standards",
        active_page="admin_standards",
    )


@app.get("/admin/standards/{standard_id}", response_class=HTMLResponse)
async def admin_standard_detail(request: Request, standard_id: int):
    return render_factory(
        request,
        "admin/standard_detail.html",
        "Standard details",
        active_page="admin_standards",
        standard_id=standard_id,
    )


@app.get(
    "/admin/standards/{standard_id}/versions/{version_number}",
    response_class=HTMLResponse,
)
async def admin_standard_version_detail(
    request: Request, standard_id: int, version_number: int
):
    return render_factory(
        request,
        "admin/standard_version_detail.html",
        "Version details",
        active_page="admin_standards",
        standard_id=standard_id,
        version_number=version_number,
    )


@app.get("/admin/requests", response_class=HTMLResponse)
async def admin_requests(request: Request):
    return render_factory(
        request,
        "admin/requests.html",
        "Requests",
        active_page="admin_requests",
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
