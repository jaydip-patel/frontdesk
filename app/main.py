from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import os

from app.core.config import settings
from app.core.logging import setup_logging
from app.db.session import Base, engine
from app.api.routes import webhooks, businesses, calls, bookings, dashboard

setup_logging()

app = FastAPI(
    title="FrontDesk AI",
    description="Voice AI Receptionist & Booking Agent — Phases 1-4",
    version="0.4.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(webhooks.router)
app.include_router(businesses.router)
app.include_router(calls.router)
app.include_router(bookings.router)
app.include_router(dashboard.router)

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.on_event("startup")
def on_startup():
    # For local/dev convenience. In production use Alembic migrations instead.
    Base.metadata.create_all(bind=engine)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "frontdesk-ai", "phases_implemented": ["1: FAQ + Message Taking", "2: Booking & Calendar", "3: Escalation & Business Logic", "4: Dashboard"]}


@app.get("/", include_in_schema=False)
def dashboard_ui():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))
