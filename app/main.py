"""MediCare AI v3 — FastAPI application entrypoint."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import settings
from .database import init_db
from .routers import admin, chat, doctors, labs, patients, prescriptions
from .seed import seed_database

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger("medicare")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting %s ...", settings.PROJECT_NAME)
    init_db()
    seed_database()
    logger.info("Startup complete.")
    yield
    logger.info("Shutting down.")


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Enterprise multi-panel medical platform with a LangGraph agent network.",
    version="3.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static file serving for uploaded / generated PDFs
app.mount("/uploads", StaticFiles(directory=str(settings.UPLOAD_DIR)), name="uploads")

app.include_router(patients.router)
app.include_router(labs.router)
app.include_router(doctors.router)
app.include_router(prescriptions.router)
app.include_router(admin.router)
app.include_router(chat.router)


@app.get("/")
def root():
    return {
        "name": settings.PROJECT_NAME,
        "status": "ok",
        "docs": "/docs",
        "panels": {
            "patient": "/patient",
            "doctor": "/doctor",
            "lab": "/lab",
            "employee": "/employee",
            "admin": "/admin",
        },
    }


@app.get("/api/health")
def health():
    return {"status": "healthy", "groq": bool(settings.GROQ_API_KEY)}