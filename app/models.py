"""Database tables."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, create_engine, event, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker
from sqlalchemy.types import TypeDecorator

from . import config


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Stores datetimes as naive UTC and always returns them timezone-aware."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80))
    password_hash: Mapped[str] = mapped_column(String(255))
    # Home page widgets: {"order": [...], "hidden": [...], "wide": [...]}; null = the default layout.
    home: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    courses: Mapped[list[Course]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False)
    # Library: set while the course is shared with other students.
    shared_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The shared course this one was copied from, if any. Kept even if the original goes away.
    copied_from_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    # Which palette colour the course wears everywhere (0-3). Set once, when the course is made.
    color: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Last opened, studied or added to; orders "recent" in the menu.
    touched_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship(back_populates="courses")
    sources: Mapped[list[Source]] = relationship(
        back_populates="course", cascade="all, delete-orphan", order_by="Source.id"
    )
    items: Mapped[list[Item]] = relationship(back_populates="course", cascade="all, delete-orphan")


class Source(Base):
    """One dropped-in lecture, set of notes or chapter, and what was made from it."""

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    text: Mapped[str] = mapped_column(Text)
    # processing | ready | failed
    status: Mapped[str] = mapped_column(String(20), default="processing")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    progress: Mapped[str | None] = mapped_column(String(80), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    # [{"heading": str, "points": [str, ...]}, ...]
    outline: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # Which week of the course this belongs to; null if the student hasn't said.
    week: Mapped[int | None] = mapped_column(Integer, nullable=True)
    opened_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    course: Mapped[Course] = relationship(back_populates="sources")
    items: Mapped[list[Item]] = relationship(back_populates="source", cascade="all, delete-orphan")


class Item(Base):
    """A board-style question, with its spaced-repetition state."""

    __tablename__ = "items"

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[int | None] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=True, index=True
    )
    kind: Mapped[str] = mapped_column(String(10))  # always "question"; flashcards were removed
    topic: Mapped[str] = mapped_column(String(160), default="")
    # card: {"front", "back"}
    # question: {"stem", "choices": [{"text", "why"}], "answer": int, "explanation", "difficulty"}
    payload: Mapped[dict] = mapped_column(JSON)

    # Scheduling. `fsrs` is the scheduler's own card state; null until first studied.
    fsrs: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    state: Mapped[str] = mapped_column(String(12), default="new")  # new | learning | review
    due: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True, index=True)
    introduced_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    reps: Mapped[int] = mapped_column(Integer, default=0)
    lapses: Mapped[int] = mapped_column(Integer, default=0)
    suspended: Mapped[bool] = mapped_column(Boolean, default=False)
    # The student's own note on this question. Private: never copied through the library.
    note: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    course: Mapped[Course] = relationship(back_populates="items")
    source: Mapped[Source | None] = relationship(back_populates="items")
    reviews: Mapped[list[Review]] = relationship(back_populates="item", cascade="all, delete-orphan")


class Review(Base):
    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), index=True)
    rating: Mapped[int] = mapped_column(Integer)  # 1 again, 2 hard, 3 good, 4 easy
    correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)  # questions only
    practice: Mapped[bool] = mapped_column(Boolean, default=False)  # true = did not reschedule
    reviewed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)

    item: Mapped[Item] = relationship(back_populates="reviews")


class Test(Base):
    """A set of questions sat in one go, like an exam block."""

    __tablename__ = "tests"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(200))
    mode: Mapped[str] = mapped_column(String(10))  # tutor | timed
    seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)  # time allowed; timed only
    item_ids: Mapped[list] = mapped_column(JSON)
    # {"<item id>": chosen option index}
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    total: Mapped[int] = mapped_column(Integer)
    correct: Mapped[int | None] = mapped_column(Integer, nullable=True)  # set when finished
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class Event(Base):
    """A date the student is working towards: an exam, a deadline, anything worth counting down to."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(10), default="exam")  # exam | deadline | other
    day: Mapped[str] = mapped_column(String(10), index=True)  # the student's local date, YYYY-MM-DD
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


# Columns added after the first release. create_all() makes new tables but won't alter old ones.
_ADDED_COLUMNS = {
    "sources": {"week": "INTEGER", "opened_at": "DATETIME"},
    "users": {"home": "JSON"},
    "items": {"note": "TEXT"},
    "courses": {"shared_at": "DATETIME", "description": "TEXT", "copied_from_id": "INTEGER", "touched_at": "DATETIME",
                "color": "INTEGER"},
}


def upgrade(engine) -> None:
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    with engine.begin() as conn:
        for table, columns in _ADDED_COLUMNS.items():
            if not inspector.has_table(table):
                continue
            have = {c["name"] for c in inspector.get_columns(table)}
            for name, kind in columns.items():
                if name not in have:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {kind}"))
        # The app is questions only now: clear out flashcards made by earlier versions.
        if inspector.has_table("items"):
            if inspector.has_table("reviews"):
                conn.execute(text("DELETE FROM reviews WHERE item_id IN (SELECT id FROM items WHERE kind = 'card')"))
            conn.execute(text("DELETE FROM items WHERE kind = 'card'"))


def make_engine(url: str | None = None):
    url = url or config.DATABASE_URL
    kwargs = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" not in url and url.startswith("sqlite:///"):
            from pathlib import Path

            Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        from sqlalchemy import event

        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _):
            dbapi_conn.execute("PRAGMA foreign_keys=ON")

    return engine


def make_session_factory(engine):
    return sessionmaker(engine, expire_on_commit=False)


COURSE_COLORS = 4


@event.listens_for(Course, "before_insert")
def _give_course_a_color(mapper, connection, course) -> None:
    """A new course takes the next palette colour after the user's existing ones, and keeps it."""
    if course.color is None:
        have = connection.execute(
            select(func.count()).select_from(Course.__table__).where(Course.__table__.c.user_id == course.user_id)
        ).scalar() or 0
        course.color = have % COURSE_COLORS


def course_tone(course) -> int:
    """The colour index for a course; older rows without one fall back to their id."""
    return course.color if course.color is not None else course.id % COURSE_COLORS
