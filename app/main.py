"""FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.api.routers import admin, athletes, auth, catalog, coaches, events, invites_public, teams, voice_jobs
from app.db.session import dispose_engine, get_db
from app.services.errors import ServiceError

_settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    await dispose_engine()


app = FastAPI(
    title="Sports scheduling API",
    lifespan=lifespan,
)


@app.exception_handler(ServiceError)
async def service_error_handler(_request: Request, exc: ServiceError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


_origins = [o.strip() for o in _settings.cors_origins.split(",") if o.strip()]
if _origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.include_router(catalog.router, prefix="/api/v1/catalog", tags=["catalog"])
app.include_router(auth.router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(admin.router, prefix="/api/v1/admin", tags=["admin"])
app.include_router(invites_public.router, prefix="/api/v1/invites", tags=["invites"])
app.include_router(teams.router, prefix="/api/v1/teams", tags=["teams"])
app.include_router(events.router, prefix="/api/v1/events", tags=["events"])
app.include_router(coaches.router, prefix="/api/v1/coaches", tags=["coaches"])
app.include_router(voice_jobs.router, prefix="/api/v1/voice-jobs", tags=["voice-jobs"])
app.include_router(athletes.router, prefix="/api/v1/athletes", tags=["athletes"])


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/health/db")
async def health_db(session: AsyncSession = Depends(get_db)):
    await session.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}
