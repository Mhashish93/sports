"""Catalog router — delegates to ``app.services.catalog_service``."""

from __future__ import annotations

from fastapi import APIRouter

from app.schemas.catalog import CatalogResponse
from app.services import catalog_service as catalog_svc

router = APIRouter()


@router.get("", response_model=CatalogResponse)
async def get_catalog() -> CatalogResponse:
    return catalog_svc.get_catalog()
