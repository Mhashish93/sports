"""Auth dependencies: Supabase JWT (ES256/RS256 via JWKS, or HS256 secret)."""

from __future__ import annotations

from dataclasses import dataclass

import jwt
from fastapi import Depends, Header, HTTPException, status
from jwt import PyJWKClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.db.models import Athlete, Coach, CoachTeam, Person
from app.db.session import get_db
from app.services.auth_link import ensure_person_linked_to_jwt

# Cache JWKS clients by JWKS URL (issuer-bound).
_jwks_clients: dict[str, PyJWKClient] = {}


def _jwks_client(jwks_url: str) -> PyJWKClient:
    if jwks_url not in _jwks_clients:
        _jwks_clients[jwks_url] = PyJWKClient(jwks_url)
    return _jwks_clients[jwks_url]


def _decode_supabase_access_token(token: str, *, audience: str, hs256_secret: str) -> dict:
    """Verify Supabase access token (GoTrue). New projects use ES256 + JWKS; legacy uses HS256 + secret."""
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from e

    alg = header.get("alg") or ""

    if alg == "HS256" and hs256_secret:
        try:
            return jwt.decode(
                token,
                hs256_secret,
                algorithms=["HS256"],
                audience=audience,
            )
        except jwt.PyJWTError as e:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from e

    if alg in ("ES256", "RS256"):
        try:
            unverified = jwt.decode(token, options={"verify_signature": False})
        except jwt.PyJWTError as e:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from e
        iss = unverified.get("iss")
        if not isinstance(iss, str) or not iss.rstrip("/").endswith("/auth/v1"):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
        jwks_url = f"{iss.rstrip('/')}/.well-known/jwks.json"
        try:
            signing_key = _jwks_client(jwks_url).get_signing_key_from_jwt(token)
            return jwt.decode(
                token,
                signing_key.key,
                algorithms=[alg],
                audience=audience,
                issuer=iss,
            )
        except jwt.PyJWTError as e:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from e

    if hs256_secret:
        try:
            return jwt.decode(
                token,
                hs256_secret,
                algorithms=["HS256"],
                audience=audience,
            )
        except jwt.PyJWTError as e:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from e

    raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid token")


def decode_bearer_access_token(authorization: str | None) -> dict:
    """Decode and verify Supabase access token from ``Authorization: Bearer``."""
    settings = get_settings()
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Missing Authorization bearer token")
    token = authorization.split(" ", 1)[1].strip()
    return _decode_supabase_access_token(
        token,
        audience=settings.supabase_jwt_audience,
        hs256_secret=settings.supabase_jwt_secret,
    )


async def resolve_current_person(
    session: AsyncSession,
    *,
    authorization: str | None,
) -> Person:
    """Resolve the logged-in ``Person`` (JWT ``sub`` → ``persons.auth_subject``)."""
    payload = decode_bearer_access_token(authorization)
    await ensure_person_linked_to_jwt(session, payload)
    sub = payload.get("sub")
    if not sub or not isinstance(sub, str):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Token missing sub")

    result = await session.execute(select(Person).where(Person.auth_subject == sub))
    person = result.scalar_one_or_none()
    if person is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail="No person row for this user. Redeem an invite, or add a persons row for your email (auto-link runs when auth_subject is empty and email is verified).",
        )
    return person


async def get_current_person(
    session: AsyncSession = Depends(get_db),
    authorization: str | None = Header(None),
) -> Person:
    """Resolve the logged-in ``Person`` (JWT ``sub`` → ``persons.auth_subject``)."""
    return await resolve_current_person(session, authorization=authorization)


@dataclass(frozen=True)
class RoutePrincipal:
    """Resolved JWT user with optional coach and athlete rows (no 403 — use guards per route)."""

    person: Person
    coach: Coach | None
    athlete: Athlete | None

    @property
    def is_player_only(self) -> bool:
        """Athlete without a coach profile (and not platform admin). Coach+athlete uses coach UX."""
        return (
            self.athlete is not None
            and self.coach is None
            and not self.person.is_platform_admin
        )

    @property
    def can_read_events(self) -> bool:
        if self.person.is_platform_admin:
            return True
        if self.coach is not None:
            return True
        return self.is_player_only


@dataclass(frozen=True)
class CoachRouteAccess:
    """Authorization for coach-scoped resources (teams, events, athletes)."""

    person: Person
    coach: Coach | None  # present when this person has a coaches row (optional for platform admins)
    all_team_scope: bool  # when True, team/event access is not limited to CoachTeam (platform admin)


async def get_route_principal(
    session: AsyncSession = Depends(get_db),
    authorization: str | None = Header(None),
) -> RoutePrincipal:
    person = await resolve_current_person(session, authorization=authorization)
    cr = await session.execute(select(Coach).where(Coach.person_id == person.id))
    coach = cr.scalar_one_or_none()
    ar = await session.execute(select(Athlete).where(Athlete.person_id == person.id))
    athlete = ar.scalar_one_or_none()
    return RoutePrincipal(person=person, coach=coach, athlete=athlete)


async def require_event_reader(
    principal: RoutePrincipal = Depends(get_route_principal),
) -> RoutePrincipal:
    if not principal.can_read_events:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Events require a coach profile, an athlete profile, or platform admin access.",
        )
    return principal


async def get_coach_route_access(
    session: AsyncSession = Depends(get_db),
    authorization: str | None = Header(None),
) -> CoachRouteAccess:
    """Like ``get_current_coach`` but allows platform admins without a coach profile (full data scope)."""
    person = await resolve_current_person(session, authorization=authorization)
    result = await session.execute(
        select(Coach).options(selectinload(Coach.person)).where(Coach.person_id == person.id)
    )
    coach = result.scalar_one_or_none()
    if person.is_platform_admin:
        return CoachRouteAccess(person=person, coach=coach, all_team_scope=True)
    if coach is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="No coach profile for this user. Accept a coach invite or ensure a coach persons row exists with your email (auto-link) or auth_subject.",
        )
    return CoachRouteAccess(person=person, coach=coach, all_team_scope=False)


async def coach_accessible_team_ids(session: AsyncSession, access: CoachRouteAccess) -> set[int] | None:
    """``None`` means all teams (platform admin). Otherwise coach's ``CoachTeam`` ids."""
    if access.all_team_scope:
        return None
    assert access.coach is not None
    r = await session.execute(select(CoachTeam.team_id).where(CoachTeam.coach_id == access.coach.id))
    return {row[0] for row in r.all()}


async def actor_coach_id_for_event_writes(session: AsyncSession, access: CoachRouteAccess) -> int:
    """``Event.created_by_coach_id`` requires a coach FK; use admin's coach or first coach in DB."""
    if access.coach is not None:
        return access.coach.id
    cid = await session.scalar(select(Coach.id).order_by(Coach.id.asc()).limit(1))
    if cid is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="No coaches in database; seed or add a coach before creating events.",
        )
    return int(cid)


async def require_platform_admin(person: Person = Depends(get_current_person)) -> Person:
    if not person.is_platform_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Platform admin required")
    return person


async def get_current_coach(
    access: CoachRouteAccess = Depends(get_coach_route_access),
) -> Coach:
    """Require a real ``Coach`` row (e.g. ``GET /coaches/me``). Platform admins without a coach profile get 403."""
    if access.coach is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="No coach profile for this user. Accept a coach invite or ensure a coach persons row exists with your email (auto-link) or auth_subject.",
        )
    return access.coach
