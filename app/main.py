"""
Compute API — a small, self-contained REST service for managing
simulated virtual compute instances.

Why this project: it's a scaled-down version of what a cloud "Compute"
team builds — CRUD endpoints over a resource (an instance), backed by a
relational database, with basic validation and simple state transitions
(provisioning -> running -> stopped -> deleted). It's intentionally small
so it's easy to explain end-to-end, but it exercises the same shape of
problem as a real instance-management API.

Run it directly:
    uvicorn app.main:app --reload

Or via Docker:
    docker compose up --build
"""
import os
import random
import string
from typing import List

from fastapi import FastAPI, HTTPException, Depends, Request, status
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.orm import Session

from . import models, schemas
from .database import engine, get_db, Base
from .auth import require_api_key
from .rate_limiter import RateLimiter

models.Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Compute API",
    description="A minimal virtual-instance management API (create/list/get/update/delete). "
    "All /instances endpoints require an 'X-API-Key' header and are rate-limited per client.",
    version="0.1.0",
)

# Rate limiting: Token Bucket algorithm, one bucket per client (keyed by
# API key when present, otherwise by IP address). Defaults to 20 requests
# burst capacity, refilling at 5 requests/second sustained — generous enough
# for normal dashboard use, but enough to stop a client hammering the API.
RATE_LIMIT_CAPACITY = float(os.getenv("RATE_LIMIT_CAPACITY", "20"))
RATE_LIMIT_REFILL_PER_SEC = float(os.getenv("RATE_LIMIT_REFILL_PER_SEC", "5"))
rate_limiter = RateLimiter(capacity=RATE_LIMIT_CAPACITY, refill_rate=RATE_LIMIT_REFILL_PER_SEC)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    # Don't rate-limit the dashboard's own static assets or docs, only the
    # actual API surface — that's what a client could hammer.
    if request.url.path.startswith("/instances") or request.url.path == "/health":
        client_key = request.headers.get("X-API-Key") or (
            request.client.host if request.client else "unknown"
        )
        if not rate_limiter.allow(client_key):
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please slow down and try again shortly."},
                headers={"Retry-After": "1"},
            )
    return await call_next(request)

# A small dashboard (static HTML/JS, no build step) that calls this same API.
# Served at / so it's the first thing you see when you open the app;
# the API itself lives under /instances and /health as before.
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


def _fake_ip() -> str:
    return ".".join(str(random.randint(1, 254)) for _ in range(4))


@app.get("/health", tags=["meta"])
def health_check():
    return {"status": "ok"}


@app.post(
    "/instances",
    response_model=schemas.InstanceOut,
    status_code=status.HTTP_201_CREATED,
    tags=["instances"],
    dependencies=[Depends(require_api_key)],
)
def create_instance(payload: schemas.InstanceCreate, db: Session = Depends(get_db)):
    if payload.region not in schemas.ALLOWED_REGIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown region '{payload.region}'. Allowed: {sorted(schemas.ALLOWED_REGIONS)}",
        )
    if payload.plan not in schemas.ALLOWED_PLANS:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown plan '{payload.plan}'. Allowed: {sorted(schemas.ALLOWED_PLANS)}",
        )

    instance = models.Instance(
        label=payload.label,
        region=payload.region,
        plan=payload.plan,
        status=models.InstanceStatus.provisioning,
    )
    db.add(instance)
    db.commit()
    db.refresh(instance)

    # Simulate async provisioning completing immediately for this demo.
    instance.status = models.InstanceStatus.running
    instance.ip_address = _fake_ip()
    db.commit()
    db.refresh(instance)

    return instance


@app.get(
    "/instances",
    response_model=List[schemas.InstanceOut],
    tags=["instances"],
    dependencies=[Depends(require_api_key)],
)
def list_instances(db: Session = Depends(get_db)):
    return (
        db.query(models.Instance)
        .filter(models.Instance.status != models.InstanceStatus.deleted)
        .order_by(models.Instance.created_at.desc())
        .all()
    )


@app.get(
    "/instances/{instance_id}",
    response_model=schemas.InstanceOut,
    tags=["instances"],
    dependencies=[Depends(require_api_key)],
)
def get_instance(instance_id: str, db: Session = Depends(get_db)):
    instance = db.get(models.Instance, instance_id)
    if not instance or instance.status == models.InstanceStatus.deleted:
        raise HTTPException(status_code=404, detail="Instance not found")
    return instance


@app.patch(
    "/instances/{instance_id}",
    response_model=schemas.InstanceOut,
    tags=["instances"],
    dependencies=[Depends(require_api_key)],
)
def update_instance(instance_id: str, payload: schemas.InstanceUpdate, db: Session = Depends(get_db)):
    instance = db.get(models.Instance, instance_id)
    if not instance or instance.status == models.InstanceStatus.deleted:
        raise HTTPException(status_code=404, detail="Instance not found")

    if payload.label is not None:
        instance.label = payload.label
    if payload.status is not None:
        instance.status = payload.status

    db.commit()
    db.refresh(instance)
    return instance


@app.delete(
    "/instances/{instance_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["instances"],
    dependencies=[Depends(require_api_key)],
)
def delete_instance(instance_id: str, db: Session = Depends(get_db)):
    instance = db.get(models.Instance, instance_id)
    if not instance or instance.status == models.InstanceStatus.deleted:
        raise HTTPException(status_code=404, detail="Instance not found")

    instance.status = models.InstanceStatus.deleted
    db.commit()
    return None
