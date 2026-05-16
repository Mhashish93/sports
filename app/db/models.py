"""SQLAlchemy models (assessment schema + voice jobs)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Person(Base):
    __tablename__ = "persons"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    # Supabase Auth `sub` (UUID string); set after signup or via seed for dev. See plans/contracts.md
    auth_subject: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    is_platform_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    coach: Mapped[Coach | None] = relationship(back_populates="person", uselist=False)
    athlete: Mapped[Athlete | None] = relationship(back_populates="person", uselist=False)


class Coach(Base):
    __tablename__ = "coaches"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("persons.id", ondelete="CASCADE"), unique=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    payment_tier: Mapped[str | None] = mapped_column(String(64), nullable=True)
    subscription_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    person: Mapped[Person] = relationship(back_populates="coach")
    team_links: Mapped[list[CoachTeam]] = relationship(back_populates="coach")
    events_created: Mapped[list[Event]] = relationship(back_populates="created_by_coach")
    voice_jobs: Mapped[list[VoiceJob]] = relationship(back_populates="coach")


class Athlete(Base):
    __tablename__ = "athletes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("persons.id", ondelete="CASCADE"), unique=True)
    position: Mapped[str | None] = mapped_column(String(64), nullable=True)

    person: Mapped[Person] = relationship(back_populates="athlete")
    team_links: Mapped[list[AthleteTeam]] = relationship(back_populates="athlete")


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    league: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sport: Mapped[str | None] = mapped_column(String(128), nullable=True)

    coach_links: Mapped[list[CoachTeam]] = relationship(back_populates="team")
    athlete_links: Mapped[list[AthleteTeam]] = relationship(back_populates="team")
    events: Mapped[list[Event]] = relationship(back_populates="team")


class CoachTeam(Base):
    __tablename__ = "coach_teams"

    coach_id: Mapped[int] = mapped_column(ForeignKey("coaches.id", ondelete="CASCADE"), primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True)

    coach: Mapped[Coach] = relationship(back_populates="team_links")
    team: Mapped[Team] = relationship(back_populates="coach_links")


class AthleteTeam(Base):
    __tablename__ = "athlete_teams"

    athlete_id: Mapped[int] = mapped_column(ForeignKey("athletes.id", ondelete="CASCADE"), primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True)

    athlete: Mapped[Athlete] = relationship(back_populates="team_links")
    team: Mapped[Team] = relationship(back_populates="athlete_links")


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)  # practice | competition
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    location: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    opposing_team: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_by_coach_id: Mapped[int] = mapped_column(ForeignKey("coaches.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)

    team: Mapped[Team] = relationship(back_populates="events")
    created_by_coach: Mapped[Coach] = relationship(back_populates="events_created")


class VoiceJob(Base):
    __tablename__ = "voice_jobs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    coach_id: Mapped[int] = mapped_column(ForeignKey("coaches.id", ondelete="CASCADE"), nullable=False)
    bucket: Mapped[str] = mapped_column(String(255), nullable=False)
    object_key: Mapped[str] = mapped_column(String(512), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, server_default="pending")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    coach: Mapped[Coach] = relationship(back_populates="voice_jobs")


class Invite(Base):
    """Invite by email: platform admin → coach/admin; coach → athlete on a team."""

    __tablename__ = "invites"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    token: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # admin | coach | athlete
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), nullable=True)
    invited_by_person_id: Mapped[int | None] = mapped_column(
        ForeignKey("persons.id", ondelete="SET NULL"), nullable=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consumed_by_sub: Mapped[str | None] = mapped_column(String(128), nullable=True)

    team: Mapped[Team | None] = relationship()
    invited_by: Mapped[Person | None] = relationship(foreign_keys=[invited_by_person_id])
