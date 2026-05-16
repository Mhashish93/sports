from __future__ import annotations

from app.catalog.constants import build_catalog_response
from app.schemas.catalog import CatalogResponse


def get_catalog() -> CatalogResponse:
    return CatalogResponse.model_validate(build_catalog_response())
