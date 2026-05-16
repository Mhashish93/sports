"""Grant platform admin to a person by email.

Usage (from repo root, with DATABASE_URL in .env):

  python -m app.set_platform_admin you@example.com

Requires an existing ``persons`` row with that email (e.g. after seed, or after redeeming a coach invite).
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from sqlalchemy import func, select

from app.db.models import Person
from app.db.session import dispose_engine, get_session_factory


async def run(email: str) -> int:
    email_n = email.strip().lower()
    factory = get_session_factory()
    async with factory() as session:
        r = await session.execute(select(Person).where(func.lower(Person.email) == email_n))
        person = r.scalar_one_or_none()
        if person is None:
            print(f"No person with email {email_n!r}. Create the row first (seed, invite, or SQL).", file=sys.stderr)
            return 1
        person.is_platform_admin = True
        await session.commit()
        print(f"OK: person id={person.id} email={person.email!r} is_platform_admin=True")
        if not person.auth_subject:
            print(
                "Note: auth_subject is still empty — link this row to your Supabase user "
                "(set persons.auth_subject to JWT sub) or sign in with an invite for this email.",
            )
        return 0


def main() -> None:
    p = argparse.ArgumentParser(description="Grant platform admin by person email.")
    p.add_argument("email", help="Person email (must match persons.email)")
    args = p.parse_args()
    try:
        code = asyncio.run(_async_main(args.email))
    except KeyboardInterrupt:
        code = 130
    sys.exit(code)


async def _async_main(email: str) -> int:
    try:
        return await run(email)
    finally:
        await dispose_engine()


if __name__ == "__main__":
    main()
