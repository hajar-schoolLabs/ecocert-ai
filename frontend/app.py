"""EcoCert AI frontend: serves the HTML pages of the Factory Space.

These routes contain no business logic. Each one only returns a Jinja2 template.
The browser then loads the data from the backend API through static/js/api.js.
"""

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

# Docs are disabled because this service exposes pages, not an API.
app = FastAPI(
    title="EcoCert AI - Frontend",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


def render(request: Request, template: str, page_title: str, **context) -> HTMLResponse:
    """Render a template with the values shared by every page."""
    return templates.TemplateResponse(
        request,
        template,
        {"page_title": page_title, **context},
    )


@app.get("/")
async def home() -> RedirectResponse:
    return RedirectResponse(url="/login")


@app.get("/login", response_class=HTMLResponse)
async def login(request: Request):
    return render(request, "login.html", "Sign in")


@app.get("/register", response_class=HTMLResponse)
async def register(request: Request):
    return render(request, "register.html", "Create an account", card_class="auth-card-wide")


@app.get("/factory/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    return render(request, "factory/dashboard.html", "Dashboard", active_page="dashboard")


@app.get("/factory/profile", response_class=HTMLResponse)
async def profile(request: Request):
    return render(request, "factory/profile.html", "Factory profile", active_page="profile")


@app.get("/factory/requests", response_class=HTMLResponse)
async def requests_list(request: Request):
    return render(request, "factory/requests.html", "My requests", active_page="requests")


# Declared before /factory/requests/{request_id} so "new" is never read as an id.
@app.get("/factory/requests/new", response_class=HTMLResponse)
async def request_new(request: Request):
    return render(request, "factory/request_new.html", "New request", active_page="new_request")


@app.get("/factory/requests/{request_id}", response_class=HTMLResponse)
async def request_detail(request: Request, request_id: int):
    return render(
        request,
        "factory/request_detail.html",
        "Request details",
        active_page="requests",
        request_id=request_id,
    )
