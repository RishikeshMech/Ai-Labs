from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import logging
from app.core.config import settings
from app.database import create_tables
from app.core.exceptions import AppException, app_exception_handler, http_exception_handler, validation_exception_handler, generic_exception_handler
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import models to ensure registration before create_all
import app.models  # noqa: F401

app = FastAPI(
    title="AI Labs API",
    description="Lab operating layer sitting between student and n8n — session, timer, progress, hints, evaluation, scoring, credentials, cost control.",
    version="1.0.0",
    openapi_tags=[
        {"name": "Labs"},
        {"name": "Sessions"},
        {"name": "Student"},
        {"name": "Instructor"},
        {"name": "Admin"},
        {"name": "AI Gateway"},
        {"name": "Test (mock only)"},
    ]
)

# CORS
origins = [o.strip() for o in settings.cors_origins.split(",")]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins + ["*"],  # allow all for MVP; stricter in prod
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Exception handlers
app.add_exception_handler(AppException, app_exception_handler)
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)

# Routers (import after app to avoid cycles)
from app.routers.labs import router as labs_router
from app.routers.sessions import router as sessions_router
from app.routers.student import router as student_router
from app.routers.instructor import router as instructor_router
from app.routers.admin import router as admin_router
from app.routers.ai_gateway_router import router as gateway_router
from app.routers.test_router import router as test_router

app.include_router(labs_router)
app.include_router(sessions_router)
app.include_router(student_router)
app.include_router(instructor_router)
app.include_router(admin_router)
app.include_router(gateway_router)
app.include_router(test_router)

@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok", "profile": settings.app_profile, "version": "1.0.0"}

@app.get("/", tags=["Health"])
def root():
    return {"message": "AI Labs API — Lab Operating Layer for n8n", "docs": "/docs", "health": "/health", "profile": settings.app_profile}

@app.on_event("startup")
def on_startup():
    logger.info(f"Starting AI Labs API — profile={settings.app_profile} db={settings.database_url[:30]}...")
    create_tables()
    # Seed LAB-001
    from app.database import SessionLocal
    from app.initial_data import seed_data
    db = SessionLocal()
    try:
        seed_data(db)
    except Exception as e:
        logger.warning(f"Seeding failed: {e}")
    finally:
        db.close()
    # Start sweep + poller scheduler
    from app.scheduling.sweep import start_sweep_scheduler
    start_sweep_scheduler()
    logger.info("AI Labs API started, OpenAPI at /docs")

@app.on_event("shutdown")
def on_shutdown():
    from app.scheduling.sweep import stop_sweep_scheduler
    stop_sweep_scheduler()
