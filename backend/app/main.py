from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .db import initialize_database
from .routers import admin, auth, rm
from .seed import seed_database
from .services.recommendation import start_refresh_scheduler, stop_refresh_scheduler
from .services.training import start_training_scheduler, stop_training_scheduler


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    seed_database()
    start_refresh_scheduler()
    start_training_scheduler()
    try:
        yield
    finally:
        stop_refresh_scheduler()
        stop_training_scheduler()


settings = get_settings()
app = FastAPI(
    title=settings["app"]["name"],
    version="4.0.0",
    description="机械设备租赁企业生命周期感知下一业务推荐平台",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings["app"]["cors_origins"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(rm.router)
app.include_router(admin.router)


@app.get("/api/health", tags=["system"])
def health() -> dict:
    return {"status": "ok", "service": "rental-enterprise-nba-api", "version": "4.0.0"}
