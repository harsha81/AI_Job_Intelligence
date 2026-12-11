from contextlib import asynccontextmanager
import os
from pathlib import Path
import threading

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from api.apify import router as apify_router
from api.applications import router as applications_router
from api.interview import router as interview_router
from api.jobs import router as jobs_router
from api.matching import router as matching_router
from api.recommendations import router as recommendations_router
from api.resume import router as resume_router
from database.crud import delete_expired_fetched_jobs, get_dashboard_summary
from database.db import ensure_all_tables
from ml.semantic_matching import preload_embedding_model

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize MySQL tables, remove expired fetched jobs, and warm up embeddings."""
    ensure_all_tables()
    delete_expired_fetched_jobs(days=30)
    if os.getenv("DISABLE_SENTENCE_TRANSFORMERS") != "1":
        threading.Thread(target=preload_embedding_model, daemon=True).start()
    yield


app = FastAPI(title="AI Career Intelligence Platform", lifespan=lifespan)

app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(FRONTEND_DIR / "templates"))

app.include_router(resume_router)
app.include_router(jobs_router)
app.include_router(apify_router)
app.include_router(matching_router)
app.include_router(recommendations_router)
app.include_router(interview_router)
app.include_router(applications_router)


@app.get("/")
def home():
    """Health-check endpoint with links to API docs and the web dashboard."""
    return {
        "message": "AI Career Intelligence Platform is running",
        "dashboard_url": "/dashboard",
        "docs_url": "/docs",
    }


@app.get("/dashboard/summary")
def dashboard_summary_api():
    """Return live dashboard KPI metrics from MySQL."""
    return get_dashboard_summary()


@app.get("/dashboard")
def dashboard_page(request: Request):
    """Render the responsive SaaS Career Intelligence Dashboard."""
    summary = get_dashboard_summary()
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"summary": summary},
    )
