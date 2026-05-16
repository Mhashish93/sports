"""Central enum definitions for catalog + request validation."""

from __future__ import annotations

from enum import StrEnum


class PaymentTier(StrEnum):
    PRO = "pro"
    BASIC = "basic"


class League(StrEnum):
    EGYPTIAN = "Egyptian League"
    PREMIER = "Premier League"


class Sport(StrEnum):
    FOOTBALL = "Football"
    HANDBALL = "Handball"
    BASKETBALL = "Basketball"


EVENT_TYPE_VALUES: tuple[str, ...] = ("practice", "competition")


def _opt(value: str, label: str) -> dict[str, str]:
    return {"value": value, "label": label}


def build_catalog_response() -> dict[str, list[dict[str, str]]]:
    return {
        "payment_tiers": [
            _opt(PaymentTier.PRO.value, "Pro"),
            _opt(PaymentTier.BASIC.value, "Basic"),
        ],
        "leagues": [_opt(m.value, m.value) for m in League],
        "sports": [_opt(m.value, m.value) for m in Sport],
        "event_types": [
            _opt("practice", "Practice"),
            _opt("competition", "Competition"),
        ],
    }
