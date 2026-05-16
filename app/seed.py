"""Load seed data: two coaches, teams, overlapping athlete (assessment scenario)."""

from __future__ import annotations

import asyncio

from sqlalchemy import delete

from app.db.models import (
    Athlete,
    AthleteTeam,
    Coach,
    CoachTeam,
    Event,
    Invite,
    Person,
    Team,
    VoiceJob,
)
from app.db.session import dispose_engine, get_session_factory


async def run_seed() -> None:
    factory = get_session_factory()
    async with factory() as session:
        await session.execute(delete(VoiceJob))
        await session.execute(delete(Event))
        await session.execute(delete(Invite))
        await session.execute(delete(AthleteTeam))
        await session.execute(delete(CoachTeam))
        await session.execute(delete(Athlete))
        await session.execute(delete(Coach))
        await session.execute(delete(Team))
        await session.execute(delete(Person))
        await session.commit()

        p1 = Person(name="Coach Alice", email="coach.alice@example.com")
        p2 = Person(name="Coach Bob", email="coach.bob@example.com")
        p3 = Person(name="Jamie Player", email="jamie+player@example.com")
        p4 = Person(name="Admin", email="m.hashish93@gmail.com", is_platform_admin=True)
        session.add_all([p1, p2, p3, p4])
        await session.flush()

        c1 = Coach(person_id=p1.id, notes="Head coach", payment_tier="pro", subscription_id=None)
        c2 = Coach(person_id=p2.id, notes="Assistant", payment_tier="basic", subscription_id=None)
        a1 = Athlete(person_id=p3.id, position="Midfielder")
        session.add_all([c1, c2, a1])
        await session.flush()

        t1 = Team(name="Nationals", league="Egyptian League", sport="Football")
        t2 = Team(name="City United", league="Premier League", sport="Football")
        session.add_all([t1, t2])
        await session.flush()

        session.add_all(
            [
                CoachTeam(coach_id=c1.id, team_id=t1.id),
                CoachTeam(coach_id=c2.id, team_id=t2.id),
                AthleteTeam(athlete_id=a1.id, team_id=t1.id),
                AthleteTeam(athlete_id=a1.id, team_id=t2.id),
            ]
        )
        await session.commit()
        print(
            "Seed complete: coaches",
            c1.id,
            c2.id,
            "athlete",
            a1.id,
            "teams",
            t1.id,
            t2.id,
            "| Admin person id",
            p4.id,
            f"email={p4.email!r} is_platform_admin=True - after Supabase signup run: "
            "UPDATE persons SET auth_subject = '<your_jwt_sub>' WHERE id = "
            + str(p4.id)
            + ";",
        )


async def _async_main() -> None:
    try:
        await run_seed()
    finally:
        await dispose_engine()


def main() -> None:
    asyncio.run(_async_main())


if __name__ == "__main__":
    main()
