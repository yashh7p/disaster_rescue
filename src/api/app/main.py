import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .db import Base, engine
from . import models  # noqa: F401
from .queue import CELERY_BROKER_URL, LOCAL_WORKER
from .routers import sos, incidents

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        Base.metadata.create_all(bind=engine, checkfirst=True)
    except Exception as exc:
        logger.warning("Skipping auto schema creation on startup: %s", exc)
    yield


app = FastAPI(
    title="FloodRescue API",
    version="1.0.0",
    description="Tier 1 academic MVP - see project_brief.md for scope.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(sos.router)
app.include_router(incidents.router)


@app.get("/health")
def health():
    db_ok = False
    redis_ok = False
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        pass
    if LOCAL_WORKER:
        redis_ok = True
    else:
        try:
            import redis
            r = redis.from_url(CELERY_BROKER_URL, socket_connect_timeout=1)
            redis_ok = bool(r.ping())
        except Exception:
            pass
    return {
        "status": "ok" if (db_ok and redis_ok) else "degraded",
        "db": db_ok,
        "redis": redis_ok,
    }
