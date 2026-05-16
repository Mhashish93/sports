"""Link Supabase JWT ``sub`` to ``persons.auth_subject`` on first login when email matches."""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Person

logger = logging.getLogger(__name__)


async def ensure_person_linked_to_jwt(session: AsyncSession, payload: dict) -> None:
    """
    If no ``Person`` has this JWT ``sub``, but a row exists with the same primary email
    and ``auth_subject`` is NULL, set ``auth_subject`` to ``sub``.

    Requires ``email_verified`` to be true when that claim is present (Supabase access tokens).
    """
    sub = payload.get("sub")
    if not sub or not isinstance(sub, str):
        return

    already = await session.execute(select(Person.id).where(Person.auth_subject == sub))
    if already.scalar_one_or_none() is not None:
        return

    verified = payload.get("email_verified")
    if verified is False:
        return

    email = payload.get("email")
    if not email or not isinstance(email, str):
        return
    email_n = email.lower().strip()

    result = await session.execute(select(Person).where(func.lower(Person.email) == email_n))
    person = result.scalar_one_or_none()
    if person is None:
        return
    if person.auth_subject is not None and person.auth_subject != sub:
        return

    person.auth_subject = sub
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        logger.warning("auth_subject link skipped (integrity): sub=%s email=%s", sub, email_n)
    else:
        await session.refresh(person)
