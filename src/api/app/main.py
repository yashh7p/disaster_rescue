import json
import logging
import os
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .db import Base, SessionLocal, engine
from . import models  # noqa: F401
from .queue import CELERY_BROKER_URL, LOCAL_WORKER
from .routers import auth, disaster, incidents, sos, webhooks
from .routers.disaster import seed_default_disaster_data
from .security import ensure_default_demo_user

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(message)s")
logger = logging.getLogger("floodrescue.api")

_START_TIME = time.monotonic()
_METRICS = {
    "requests_total": 0,
    "errors_5xx": 0,
    "errors_4xx": 0,
    "latencies_ms": deque(maxlen=500),
}

RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "120"))
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        Base.metadata.create_all(bind=engine, checkfirst=True)
        db = SessionLocal()
        try:
            ensure_default_demo_user(db)
            seed_default_disaster_data(db)
        finally:
            db.close()
    except Exception as exc:
        logger.warning(json.dumps({"event": "startup_db_skip", "error": str(exc)}))
    yield


app = FastAPI(
    title="FloodRescue API",
    version="1.0.0",
    description="Tier 1 academic MVP - see project_brief.md for scope.",
    lifespan=lifespan,
)

_raw_origins = os.getenv(
    "ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173",
)
ALLOWED_ORIGINS = [o.strip() for o in _raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-Webhook-Signature", "X-Webhook-Timestamp", "X-Payment-Signature"],
    expose_headers=["X-Total-Count", "X-Cache", "X-Request-ID", "X-RateLimit-Limit", "X-RateLimit-Remaining"],
)


@app.middleware("http")
async def security_rate_limit_and_observability(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    t0 = time.perf_counter()

    # Sliding-window rate limiter (#10)
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    bucket = _RATE_BUCKETS[client_ip]
    while bucket and (now - bucket[0]) > 60.0:
        bucket.popleft()
    if RATE_LIMIT_PER_MIN > 0 and len(bucket) >= RATE_LIMIT_PER_MIN:
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded. Try again shortly."},
            headers={
                "X-Request-ID": req_id,
                "X-RateLimit-Limit": str(RATE_LIMIT_PER_MIN),
                "X-RateLimit-Remaining": "0",
            },
        )
    bucket.append(now)
    remaining = max(0, RATE_LIMIT_PER_MIN - len(bucket))

    try:
        response = await call_next(request)
    except Exception as exc:
        _METRICS["requests_total"] += 1
        _METRICS["errors_5xx"] += 1
        logger.error(json.dumps({
            "event": "unhandled_exception",
            "request_id": req_id,
            "method": request.method,
            "path": request.url.path,
            "error": str(exc),
        }))
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error", "request_id": req_id},
            headers={"X-Request-ID": req_id},
        )

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    _METRICS["requests_total"] += 1
    _METRICS["latencies_ms"].append(elapsed_ms)
    if response.status_code >= 500:
        _METRICS["errors_5xx"] += 1
    elif response.status_code >= 400:
        _METRICS["errors_4xx"] += 1

    # Security headers (#4, #7, #46)
    response.headers["X-Request-ID"] = req_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
    if request.url.scheme == "https" or request.headers.get("X-Forwarded-Proto") == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["X-RateLimit-Limit"] = str(RATE_LIMIT_PER_MIN)
    response.headers["X-RateLimit-Remaining"] = str(remaining)

    logger.info(json.dumps({
        "event": "http_request",
        "request_id": req_id,
        "method": request.method,
        "path": request.url.path,
        "status": response.status_code,
        "duration_ms": elapsed_ms,
    }))
    return response


app.include_router(auth.router)
app.include_router(sos.router)
app.include_router(incidents.router)
app.include_router(webhooks.router)
app.include_router(disaster.router)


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


@app.get("/metrics")
def metrics():
    """Lightweight performance & uptime monitoring endpoint (#41, #42)."""
    lats = sorted(_METRICS["latencies_ms"])
    avg_ms = round(sum(lats) / len(lats), 2) if lats else 0.0
    p95_ms = round(lats[int(len(lats) * 0.95)], 2) if lats else 0.0
    return {
        "uptime_seconds": round(time.monotonic() - _START_TIME, 1),
        "requests_total": _METRICS["requests_total"],
        "errors_4xx": _METRICS["errors_4xx"],
        "errors_5xx": _METRICS["errors_5xx"],
        "avg_latency_ms": avg_ms,
        "p95_latency_ms": p95_ms,
    }
