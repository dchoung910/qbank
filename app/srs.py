"""Spaced repetition: scheduling (FSRS) and building the day's study queue."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fsrs import Card, Rating, Scheduler, State
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Course, Item, Review

AGAIN, HARD, GOOD, EASY = 1, 2, 3, 4

# An item that comes due again within this window is shown again in the same sitting.
SAME_SESSION = timedelta(minutes=20)

# New material is mixed so recall cards come before the vignettes that build on them.
NEW_CARDS_PER_QUESTION = 3

_scheduler = Scheduler()
_preview_scheduler = Scheduler(enable_fuzzing=False)

_STATE_NAMES = {State.Learning: "learning", State.Review: "review", State.Relearning: "learning"}


def _load(item: Item) -> Card:
    return Card.from_dict(item.fsrs) if item.fsrs else Card()


def apply_review(item: Item, rating: int, now: datetime | None = None) -> timedelta:
    """Reschedule ``item`` after a review. Returns how long until it is due again."""
    now = now or datetime.now(timezone.utc)
    if rating not in (AGAIN, HARD, GOOD, EASY):
        raise ValueError(f"rating must be 1-4, got {rating!r}")
    was_review = item.state == "review"
    card, _ = _scheduler.review_card(_load(item), Rating(rating), review_datetime=now)
    item.fsrs = card.to_dict()
    item.state = _STATE_NAMES[card.state]
    item.due = card.due
    item.reps = (item.reps or 0) + 1
    if rating == AGAIN and was_review:
        item.lapses = (item.lapses or 0) + 1
    if item.introduced_at is None:
        item.introduced_at = now
    return card.due - now


def preview(item: Item, now: datetime | None = None) -> dict[int, str]:
    """For each rating, a short label for when the item would come back."""
    now = now or datetime.now(timezone.utc)
    labels = {}
    for rating in (AGAIN, HARD, GOOD, EASY):
        card, _ = _preview_scheduler.review_card(_load(item), Rating(rating), review_datetime=now)
        labels[rating] = humanize(card.due - now)
    return labels


def humanize(delta: timedelta) -> str:
    seconds = max(delta.total_seconds(), 0)
    minutes = seconds / 60
    if minutes < 1:
        return "<1 min"
    if minutes < 60:
        return f"{round(minutes)} min"
    hours = minutes / 60
    if hours < 24:
        return f"{round(hours)} hr"
    days = hours / 24
    if days < 30:
        n = round(days)
        return f"{n} day" if n == 1 else f"{n} days"
    if days < 365:
        n = round(days / 30.4)
        return f"{n} mo"
    return f"{days / 365:.1f} yr"


def day_start(now: datetime, tz_offset_minutes: int = 0) -> datetime:
    """Start of the student's local day, as a UTC instant.

    ``tz_offset_minutes`` is what JavaScript's ``getTimezoneOffset()`` returns
    (minutes *behind* UTC, so New York in winter is 300).
    """
    local = now - timedelta(minutes=tz_offset_minutes)
    local_midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return local_midnight + timedelta(minutes=tz_offset_minutes)


def _scope(user_id: int, course_id: int | None, source_id: int | None = None):
    stmt = select(Item).join(Course).where(Course.user_id == user_id, Item.suspended.is_(False))
    if course_id is not None:
        stmt = stmt.where(Item.course_id == course_id)
    if source_id is not None:
        stmt = stmt.where(Item.source_id == source_id)
    return stmt


def new_allowance(db: Session, user_id: int, now: datetime, per_day: int, tz_offset: int = 0) -> int:
    """How many more new items the student may start today."""
    introduced = db.scalar(
        select(func.count(Item.id))
        .join(Course)
        .where(Course.user_id == user_id, Item.introduced_at >= day_start(now, tz_offset))
    )
    return max(per_day - (introduced or 0), 0)


def due_items(
    db: Session, user_id: int, course_id: int | None, now: datetime, source_id: int | None = None
) -> list[Item]:
    stmt = _scope(user_id, course_id, source_id).where(Item.state != "new", Item.due <= now).order_by(Item.due)
    return list(db.scalars(stmt))


def new_items(
    db: Session, user_id: int, course_id: int | None, limit: int, source_id: int | None = None
) -> list[Item]:
    if limit <= 0:
        return []
    base = _scope(user_id, course_id, source_id).where(Item.state == "new").order_by(Item.id)
    cards = list(db.scalars(base.where(Item.kind == "card").limit(limit)))
    questions = list(db.scalars(base.where(Item.kind == "question").limit(limit)))
    mixed: list[Item] = []
    while len(mixed) < limit and (cards or questions):
        for _ in range(NEW_CARDS_PER_QUESTION):
            if cards and len(mixed) < limit:
                mixed.append(cards.pop(0))
        if questions and len(mixed) < limit:
            mixed.append(questions.pop(0))
    return mixed


def build_queue(
    db: Session,
    user_id: int,
    course_id: int | None,
    now: datetime,
    per_day: int,
    tz_offset: int = 0,
    source_id: int | None = None,
) -> list[Item]:
    """Today's sitting: everything due, with today's new items spread through it."""
    due = due_items(db, user_id, course_id, now, source_id)
    fresh = new_items(db, user_id, course_id, new_allowance(db, user_id, now, per_day, tz_offset), source_id)
    if not fresh:
        return due
    if not due:
        return fresh
    queue: list[Item] = []
    step = max(len(due) // len(fresh), 1)
    fresh_iter = iter(fresh)
    for i, item in enumerate(due, start=1):
        queue.append(item)
        if i % step == 0:
            nxt = next(fresh_iter, None)
            if nxt is not None:
                queue.append(nxt)
    queue.extend(fresh_iter)
    return queue


def counts(
    db: Session,
    user_id: int,
    course_id: int | None,
    now: datetime,
    per_day: int,
    tz_offset: int = 0,
    source_id: int | None = None,
):
    """(due now, new available today) for a lecture, a course or everything."""
    due = len(due_items(db, user_id, course_id, now, source_id))
    fresh = len(new_items(db, user_id, course_id, new_allowance(db, user_id, now, per_day, tz_offset), source_id))
    return due, fresh


def streak(db: Session, user_id: int, now: datetime, tz_offset: int = 0) -> tuple[int, list[bool]]:
    """Consecutive study days ending today (or yesterday), and the last 14 days as booleans."""
    since = day_start(now, tz_offset) - timedelta(days=400)
    stamps = db.scalars(
        select(Review.reviewed_at).where(Review.user_id == user_id, Review.reviewed_at >= since)
    )
    offset = timedelta(minutes=tz_offset)
    days = {(ts - offset).date() for ts in stamps}
    today = (now - offset).date()
    last14 = [(today - timedelta(days=d)) in days for d in range(13, -1, -1)]
    cursor = today if today in days else today - timedelta(days=1)
    run = 0
    while cursor in days:
        run += 1
        cursor -= timedelta(days=1)
    return run, last14
