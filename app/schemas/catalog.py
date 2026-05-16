from pydantic import BaseModel


class CatalogOption(BaseModel):
    value: str
    label: str


class CatalogResponse(BaseModel):
    payment_tiers: list[CatalogOption]
    leagues: list[CatalogOption]
    sports: list[CatalogOption]
    event_types: list[CatalogOption]
