"""QBank web app: pages, JSON endpoints and the background generation job."""

from __future__ import annotations

import logging
import random
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup, escape
from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from . import auth, config, generate, ingest, sample, srs
from .icons import ICONS
from .models import Base, Course, course_tone, Event, Item, Review, Source, Test, User, make_engine, make_session_factory, upgrade

log = logging.getLogger("qbank")
HERE = Path(__file__).resolve().parent


def icon(name: str, size: int = 18) -> Markup:
    return Markup(
        f'<svg class="icon" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" '
        f'aria-hidden="true">{ICONS[name]}</svg>'
    )


def inline_markdown(text: str) -> Markup:
    """Escape, then allow **bold**: the only formatting generated material uses."""
    escaped = str(escape(text or ""))
    return Markup(re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped))


def when_due(item: Item) -> str:
    if item.state == "new" or item.due is None:
        return "New"
    remaining = item.due - datetime.now(timezone.utc)
    if remaining.total_seconds() <= 0:
        return "Due now"
    return f"In {srs.humanize(remaining)}"


class NotSignedIn(Exception):
    pass


class ReviewIn(BaseModel):
    rating: int | None = None  # cards: 1-4
    choice: int | None = None  # questions: index of the chosen option
    unsure: bool = False  # questions: right, but it was a guess
    practice: bool = False  # log only; leave the schedule alone


MILESTONES = [5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000]
QUICK_SIZE = 20
COURSE_SORTS = {"recent": "Recent", "name": "Name", "due": "Most due", "new": "Newest"}
EVENT_KINDS = {"exam": "Exam", "deadline": "Deadline", "other": "Date"}


class EventIn(BaseModel):
    title: str
    day: str
    kind: str = "exam"


class TestAnswer(BaseModel):
    item: int
    choice: int | None = None


def parse_week(value: str | None) -> int | None:
    value = (value or "").strip()
    if value.isdigit() and 1 <= int(value) <= 60:
        return int(value)
    return None


def week_ranges(weeks: list[int]) -> str:
    """[3, 4, 5, 8] -> "Weeks 3–5, 8"."""
    weeks = sorted(set(weeks))
    if not weeks:
        return ""
    runs, start, prev = [], weeks[0], weeks[0]
    for w in weeks[1:] + [None]:
        if w is not None and w == prev + 1:
            prev = w
            continue
        runs.append(str(start) if start == prev else f"{start}–{prev}")
        if w is not None:
            start = prev = w
    return ("Week " if len(weeks) == 1 else "Weeks ") + ", ".join(runs)


# Home page widgets, in their default order. "wide" ones span two columns to begin with.
WIDGETS = {
    "calendar": "Calendar",
    "progress": "Your progress",
    "courses": "Your courses",
    "weak": "Needs another look",
}
WIDE_BY_DEFAULT = ["calendar", "courses"]


class HomeLayout(BaseModel):
    order: list[str] = []
    hidden: list[str] = []
    wide: list[str] = []


def home_layout(saved: dict | None) -> dict:
    """The student's saved layout, tolerant of widgets added or removed since they saved it."""
    saved = saved or {}
    order = [w for w in saved.get("order", []) if w in WIDGETS]
    order += [w for w in WIDGETS if w not in order]
    return {
        "order": list(dict.fromkeys(order)),
        "hidden": [w for w in saved.get("hidden", []) if w in WIDGETS],
        "wide": [w for w in saved.get("wide", WIDE_BY_DEFAULT) if w in WIDGETS],
    }


class ChoiceEdit(BaseModel):
    text: str
    why: str = ""


class ItemEdit(BaseModel):
    topic: str | None = None
    front: str | None = None
    back: str | None = None
    stem: str | None = None
    choices: list[ChoiceEdit] | None = None
    answer: int | None = None
    explanation: str | None = None


def create_app(database_url: str | None = None, generator: generate.Generator | None = None) -> FastAPI:
    engine = make_engine(database_url)
    Base.metadata.create_all(engine)
    upgrade(engine)
    SessionLocal = make_session_factory(engine)
    run_generator = generator or generate.generate_study_set

    # Anything still "processing" was cut off by a restart.
    with SessionLocal() as db:
        db.execute(
            update(Source)
            .where(Source.status == "processing")
            .values(status="failed", error="This was interrupted. Retry to finish it.", progress=None)
        )
        db.commit()

    app = FastAPI(title="QBank", docs_url=None, redoc_url=None)
    app.add_middleware(
        SessionMiddleware,
        secret_key=config.secret_key(),
        session_cookie="qbank_session",
        max_age=60 * 60 * 24 * 30,
        same_site="lax",
        https_only=config.HTTPS_ONLY,
    )
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    templates = Jinja2Templates(directory=HERE / "templates")
    templates.env.globals["icon"] = icon
    templates.env.filters["md"] = inline_markdown
    templates.env.filters["when"] = when_due

    # ---------------------------------------------------------------- helpers

    def get_db():
        with SessionLocal() as db:
            yield db

    def tz_offset(request: Request) -> int:
        try:
            return max(-840, min(840, int(request.cookies.get("tzo", "0"))))
        except ValueError:
            return 0

    def current_user(request: Request, db: Session = Depends(get_db)) -> User:
        user_id = request.session.get("uid")
        user = db.get(User, user_id) if user_id else None
        if user is None:
            request.session.clear()
            raise NotSignedIn()
        return user

    @app.exception_handler(NotSignedIn)
    async def _not_signed_in(request: Request, _exc: NotSignedIn):
        if request.url.path.startswith("/api/"):
            return JSONResponse({"error": "Not signed in"}, status_code=401)
        return RedirectResponse("/login", status_code=303)

    def own_course(db: Session, user: User, course_id: int) -> Course:
        course = db.get(Course, course_id)
        if course is None or course.user_id != user.id:
            raise HTTPException(404, "Course not found")
        return course

    def own_item(db: Session, user: User, item_id: int) -> Item:
        item = db.get(Item, item_id)
        if item is None or item.course.user_id != user.id:
            raise HTTPException(404, "Item not found")
        return item

    def own_source(db: Session, user: User, source_id: int) -> Source:
        source = db.get(Source, source_id)
        if source is None or source.course.user_id != user.id:
            raise HTTPException(404, "Source not found")
        return source

    def sort_courses(rows: list[dict], request: Request) -> list[dict]:
        """Courses in the order the student picked: recently used, by name, most due, or newest."""
        how = request.cookies.get("csort", "recent")
        if how == "name":
            return sorted(rows, key=lambda r: r["name"].lower())
        if how == "due":
            return sorted(rows, key=lambda r: (-r["due"], -r["recent"]))
        if how == "new":
            return sorted(rows, key=lambda r: -r["id"])
        return sorted(rows, key=lambda r: (-r["recent"], -r["id"]))

    templates.env.globals["sort_courses"] = sort_courses
    templates.env.globals["COURSE_SORTS"] = COURSE_SORTS
    templates.env.globals["tone"] = course_tone

    def page(request: Request, template: str, /, **context) -> HTMLResponse:
        return templates.TemplateResponse(request, template, context)

    def item_json(item: Item, now: datetime) -> dict:
        return {
            "id": item.id,
            "kind": item.kind,
            "topic": item.topic,
            "course": item.course.name,
            "courseId": item.course_id,
            "isNew": item.state == "new",
            "payload": item.payload,
            "preview": srs.preview(item, now),
        }

    def kind_counts(db: Session, course_ids: list[int]) -> dict[int, dict[str, int]]:
        out = {cid: {"card": 0, "question": 0, "learned": 0} for cid in course_ids}
        if not course_ids:
            return out
        rows = db.execute(
            select(Item.course_id, Item.kind, Item.state != "new", func.count(Item.id))
            .where(Item.course_id.in_(course_ids))
            .group_by(Item.course_id, Item.kind, Item.state != "new")
        )
        for course_id, kind, learned, n in rows:
            out[course_id][kind] += n
            if learned:
                out[course_id]["learned"] += n
        return out

    def nav_context(db: Session, user: User, now: datetime, tzo: int, active) -> dict:
        """What the left menu needs: every course with its due count, and the total due."""
        courses = list(db.scalars(select(Course).where(Course.user_id == user.id).order_by(Course.id.desc())))
        per_kind = kind_counts(db, [c.id for c in courses])
        rows = []
        for course in courses:
            due, fresh = srs.counts(db, user.id, course.id, now, config.NEW_PER_DAY, tzo)
            k = per_kind[course.id]
            rows.append(
                {"id": course.id, "name": course.name, "course": course, "due": due + fresh, "due_only": due,
                 "recent": int((course.touched_at or course.created_at).timestamp() * 1000),
                 "fresh": fresh, **k, "total": k["card"] + k["question"]}
            )
        due_all, fresh_all = srs.counts(db, user.id, None, now, config.NEW_PER_DAY, tzo)
        # Recent: lectures by when they were last opened, or added if never opened.
        touched = func.coalesce(Source.opened_at, Source.created_at)
        recent = list(
            db.scalars(
                select(Source)
                .join(Course)
                .where(Course.user_id == user.id, Source.status == "ready")
                .order_by(touched.desc(), Source.id.desc())
                .limit(4)
            )
        )
        lectures = [
            {"id": sid, "title": title, "course": name}
            for sid, title, name in db.execute(
                select(Source.id, Source.title, Course.name).join(Course)
                .where(Course.user_id == user.id, Source.status == "ready").order_by(touched.desc()).limit(400)
            )
        ]
        return {
            "courses": rows, "due": due_all + fresh_all, "due_only": due_all, "fresh": fresh_all,
            "active": active, "recent": recent, "lectures": lectures,
        }

    def own_test(db: Session, user: User, test_id: int) -> Test:
        test = db.get(Test, test_id)
        if test is None or test.user_id != user.id:
            raise HTTPException(404, "Test not found")
        return test

    def question_pool(db: Session, user: User) -> list[dict]:
        """Every question the student has, with its week and how they last did on it."""
        week_ago = datetime.now(timezone.utc) - timedelta(days=7)
        rows = db.execute(
            select(Item.id, Item.course_id, Item.source_id, Source.week, Item.topic, Source.created_at)
            .join(Course, Item.course_id == Course.id)
            .outerjoin(Source, Item.source_id == Source.id)
            .where(Course.user_id == user.id, Item.kind == "question", Item.suspended.is_(False))
        ).all()
        last: dict[int, bool] = {}
        for item_id, correct in db.execute(
            select(Review.item_id, Review.correct)
            .where(Review.user_id == user.id, Review.correct.is_not(None))
            .order_by(Review.reviewed_at, Review.id)
        ):
            last[item_id] = correct
        return [
            {
                "id": item_id, "course": course_id, "source": source_id, "week": week or 0,
                "status": "unseen" if item_id not in last else "ok" if last[item_id] else "missed",
                "topic": topic or "", "recent": bool(added and added >= week_ago),
            }
            for item_id, course_id, source_id, week, topic, added in rows
        ]

    def quick_tests(pool: list[dict], names: dict[int, str]) -> list[dict]:
        """One-click tests: the counts shown are what each would draw from."""
        missed = [q for q in pool if q["status"] == "missed"]
        quick = [
            {"key": "missed", "title": "Missed questions", "note": "Everything you got wrong last time.", "n": len(missed)},
            {"key": "recent", "title": "This week's lectures", "note": "Questions from material added in the last 7 days.",
             "n": sum(1 for q in pool if q["recent"])},
            {"key": "mixed", "title": "Mixed block", "note": "A random set across all your courses.", "n": len(pool)},
        ]
        by_topic: dict[tuple[int, str], int] = {}
        for q in missed:
            if q["topic"]:
                by_topic[(q["course"], q["topic"])] = by_topic.get((q["course"], q["topic"]), 0) + 1
        if by_topic:
            (course_id, topic), _ = max(by_topic.items(), key=lambda kv: (kv[1], kv[0][1]))
            quick.append(
                {"key": f"topic:{course_id}:{topic}", "title": "Weakest topic", "note": f"{topic} · {names.get(course_id, '')}",
                 "n": sum(1 for q in pool if q["course"] == course_id and q["topic"] == topic)}
            )
        for q in quick:
            q["take"] = min(q["n"], QUICK_SIZE)
        return quick

    def finish_test(db: Session, test: Test, now: datetime) -> None:
        if test.finished_at is not None:
            return
        items = {i.id: i for i in db.scalars(select(Item).where(Item.id.in_(test.item_ids)))}
        correct = 0
        for key, choice in (test.answers or {}).items():
            item = items.get(int(key))
            if item is None:
                continue
            right = choice == item.payload["answer"]
            correct += right
            if test.mode == "timed":  # tutor answers were logged as they were given
                db.add(
                    Review(user_id=test.user_id, item_id=item.id, rating=srs.GOOD if right else srs.AGAIN,
                           correct=right, practice=True)
                )
        test.correct = correct
        test.finished_at = now

    def tests_page_context(db: Session, user: User, request: Request, **extra) -> dict:
        now = datetime.now(timezone.utc)
        nav = nav_context(db, user, now, tz_offset(request), "tests")
        pool = question_pool(db, user)
        groups = []
        for c in nav["courses"]:
            mine = [q for q in pool if q["course"] == c["id"]]
            if not mine:
                continue
            weeks = sorted({q["week"] for q in mine}, key=lambda w: (w == 0, w))
            groups.append(
                {"id": c["id"], "name": c["name"], "n": len(mine),
                 "weeks": [{"week": w, "n": sum(1 for q in mine if q["week"] == w)} for w in weeks]}
            )
        past = list(db.scalars(select(Test).where(Test.user_id == user.id).order_by(Test.started_at.desc(), Test.id.desc()).limit(60)))
        done = [t for t in past if t.finished_at is not None and t.total]
        scores = [round(100 * (t.correct or 0) / t.total) for t in done]
        stats = {
            "taken": len(done),
            "average": round(sum(scores) / len(scores)) if scores else None,
            "best": max(scores) if scores else None,
            "answered": sum(t.total for t in done),
            "trend": list(reversed(scores[:10])),  # oldest first
        }
        context = {"user": user, "nav": nav, "pool": pool, "groups": groups, "past": past, "error": None,
                   "lecture": None, "pre_course": None, "pre_week": None, "stats": stats,
                   "resume": next((t for t in past if t.finished_at is None), None),
                   "quick": quick_tests(pool, {c["id"]: c["name"] for c in nav["courses"]})}
        context.update(extra)
        return context


    # ------------------------------------------------------------- generation

    def process_source(source_id: int) -> None:
        """Background job: write and store the study material for one source."""
        with SessionLocal() as db:
            source = db.get(Source, source_id)
            if source is None:
                return
            title, text = source.title, source.text

        def progress(message: str) -> None:
            with SessionLocal() as db:
                db.execute(update(Source).where(Source.id == source_id).values(progress=message))
                db.commit()

        try:
            study = run_generator(title, text, progress)
            error = None
        except generate.GenerationError as exc:
            study, error = None, str(exc)
        except Exception:  # keep the job from dying silently; the student sees a retry
            log.exception("Generation crashed for source %s", source_id)
            study, error = None, "Something went wrong while writing this. Try again."

        with SessionLocal() as db:
            source = db.get(Source, source_id)
            if source is None:  # deleted while we worked
                return
            source.progress = None
            if study is None:
                source.status, source.error = "failed", error
                db.commit()
                return
            source.status, source.error = "ready", None
            source.summary = study.summary
            source.outline = [s.model_dump() for s in study.outline]
            for item in list(source.items):  # a retry replaces earlier output
                db.delete(item)
            for card in study.cards:
                db.add(
                    Item(
                        course_id=source.course_id,
                        source_id=source.id,
                        kind="card",
                        topic=card.topic[:160],
                        payload={"front": card.front, "back": card.back},
                    )
                )
            for q in study.questions:
                db.add(
                    Item(
                        course_id=source.course_id,
                        source_id=source.id,
                        kind="question",
                        topic=q.topic[:160],
                        payload={
                            "stem": q.stem,
                            "choices": [c.model_dump() for c in q.choices],
                            "answer": q.answer_index,
                            "explanation": q.explanation,
                            "difficulty": q.difficulty,
                        },
                    )
                )
            db.commit()

    # ------------------------------------------------------------------- auth

    @app.get("/login", response_class=HTMLResponse)
    def login_page(request: Request):
        if request.session.get("uid"):
            return RedirectResponse("/", status_code=303)
        return page(request, "auth.html", mode="login", error=None, email="", name="")

    # Coming through the door: the home page plays its arrival once after signing in.
    @app.post("/login", response_class=HTMLResponse)
    def login(request: Request, email: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
        email = email.strip().lower()
        user = db.scalar(select(User).where(User.email == email))
        if user is None or not auth.verify_password(password, user.password_hash):
            return page(
                request, "auth.html", mode="login", email=email, name="",
                error="That email and password don't match an account.",
            )
        request.session["uid"] = user.id
        request.session["entering"] = True
        return RedirectResponse("/", status_code=303)

    @app.get("/signup", response_class=HTMLResponse)
    def signup_page(request: Request):
        if request.session.get("uid"):
            return RedirectResponse("/", status_code=303)
        return page(request, "auth.html", mode="signup", error=None, email="", name="")

    @app.post("/signup", response_class=HTMLResponse)
    def signup(
        request: Request,
        name: str = Form(...),
        email: str = Form(...),
        password: str = Form(...),
        db: Session = Depends(get_db),
    ):
        name, email = name.strip()[:80], email.strip().lower()
        error = None
        if not name:
            error = "Tell us what to call you."
        elif not auth.EMAIL_RE.match(email) or len(email) > 255:
            error = "That doesn't look like an email address."
        elif len(password) < auth.MIN_PASSWORD:
            error = f"Use a password of at least {auth.MIN_PASSWORD} characters."
        elif db.scalar(select(User.id).where(User.email == email)):
            error = "There's already an account with that email. Sign in instead."
        if error:
            return page(request, "auth.html", mode="signup", error=error, email=email, name=name)
        user = User(name=name, email=email, password_hash=auth.hash_password(password))
        db.add(user)
        db.flush()
        sample.create_sample_course(db, user)
        db.commit()
        request.session["uid"] = user.id
        request.session["entering"] = True
        return RedirectResponse("/", status_code=303)

    @app.post("/logout")
    def logout(request: Request):
        request.session.clear()
        return RedirectResponse("/login", status_code=303)

    # ------------------------------------------------------------------ pages

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
        now = datetime.now(timezone.utc)
        tzo = tz_offset(request)
        nav = nav_context(db, user, now, tzo, "home")
        cards = [{**c, "due": c["due_only"]} for c in nav["courses"]]
        due_all, fresh_all = nav["due_only"], nav["fresh"]
        total = sum(c["total"] for c in cards)
        learned = sum(c["learned"] for c in cards)

        answered, recalled = db.execute(
            select(func.count(Review.id), func.count(Review.id).filter(_recalled())).where(
                Review.user_id == user.id
            )
        ).one()
        run, last14 = srs.streak(db, user.id, now, tzo)
        week_now, week_before = db.execute(
            select(
                func.count(Review.id).filter(Review.reviewed_at >= now - timedelta(days=7)),
                func.count(Review.id).filter(Review.reviewed_at < now - timedelta(days=7)),
            ).where(Review.user_id == user.id, Review.reviewed_at >= now - timedelta(days=14))
        ).one()
        goal = next((m for m in MILESTONES if m > learned), None)
        reached = max((m for m in MILESTONES if m <= learned), default=0)
        hour = (now - timedelta(minutes=tzo)).hour
        greeting = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
        return page(
            request,
            "home.html",
            user=user,
            nav=nav,
            accept=",".join(sorted(ingest.SUPPORTED)),
            can_generate=config.generation_configured() or generator is not None,
            greeting=greeting,
            courses=cards,
            due=due_all,
            fresh=fresh_all,
            total=total,
            learned=learned,
            answered=answered,
            accuracy=round(100 * recalled / answered) if answered else None,
            recalled=recalled,
            streak=run,
            week_now=week_now,
            week_before=week_before,
            goal=goal,
            goal_from=reached,
            last14=last14,
            today=(now - timedelta(minutes=tzo)).strftime("%a, %b %-d, %Y"),
            entering=bool(request.session.pop("entering", False)),
            layout=home_layout(user.home),
            widgets=WIDGETS,
            calendar=calendar_data(db, user, now, tzo),
            weak=weak_topics(db, user, now),
        )

    def calendar_data(db: Session, user: User, now: datetime, tzo: int) -> dict:
        """Per local day: how much was answered (past) and how much falls due (ahead)."""
        local = lambda moment: (moment - timedelta(minutes=tzo)).date().isoformat()
        studied: dict[str, int] = {}
        for (when,) in db.execute(
            select(Review.reviewed_at).where(Review.user_id == user.id, Review.reviewed_at >= now - timedelta(days=200))
        ):
            studied[local(when)] = studied.get(local(when), 0) + 1
        due: dict[str, int] = {}
        today = local(now)
        for (when,) in db.execute(
            select(Item.due).join(Course).where(
                Course.user_id == user.id, Item.state != "new", Item.suspended.is_(False), Item.due.is_not(None),
                Item.due <= now + timedelta(days=120),
            )
        ):
            day = max(local(when), today)  # anything overdue is due today
            due[day] = due.get(day, 0) + 1
        events = [
            {"id": e.id, "title": e.title, "kind": e.kind, "day": e.day}
            for e in db.scalars(select(Event).where(Event.user_id == user.id).order_by(Event.day, Event.id))
        ]
        return {"today": today, "studied": studied, "due": due, "events": events}

    @app.post("/api/events")
    def add_event(body: EventIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
        title = body.title.strip()[:120]
        try:
            day = date.fromisoformat(body.day).isoformat()
        except ValueError:
            raise HTTPException(422, "That date doesn't look right.")
        if not title:
            raise HTTPException(422, "Give it a name.")
        if db.scalar(select(func.count(Event.id)).where(Event.user_id == user.id)) >= 200:
            raise HTTPException(422, "That's a lot of dates. Remove some first.")
        event = Event(user_id=user.id, title=title, day=day, kind=body.kind if body.kind in EVENT_KINDS else "other")
        db.add(event)
        db.commit()
        return {"id": event.id, "title": event.title, "kind": event.kind, "day": event.day}

    @app.post("/api/events/{event_id}/delete")
    def delete_event(event_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
        event = db.get(Event, event_id)
        if not event or event.user_id != user.id:
            raise HTTPException(404)
        db.delete(event)
        db.commit()
        return {"ok": True}

    def weak_topics(db: Session, user: User, now: datetime) -> list[dict]:
        """Topics missed most in the last 30 days."""
        missed = func.count(Review.id)
        rows = db.execute(
            select(Item.topic, Course.id, Course.name, missed)
            .join(Item, Review.item_id == Item.id)
            .join(Course, Item.course_id == Course.id)
            .where(
                Review.user_id == user.id, Review.reviewed_at >= now - timedelta(days=30), Item.topic != "",
                (Review.correct.is_(False)) | (Review.correct.is_(None) & (Review.rating == srs.AGAIN)),
            )
            .group_by(Item.topic, Course.id, Course.name)
            .order_by(missed.desc(), Item.topic)
            .limit(5)
        ).all()
        return [{"topic": t, "course_id": cid, "course": name, "missed": n} for t, cid, name, n in rows]

    @app.put("/api/home")
    def api_home_layout(body: HomeLayout, user: User = Depends(current_user), db: Session = Depends(get_db)):
        user.home = home_layout(body.model_dump())
        db.commit()
        return {"ok": True, **user.home}

    @app.post("/home/reset")
    def reset_home_layout(user: User = Depends(current_user), db: Session = Depends(get_db)):
        user.home = None
        db.commit()
        return RedirectResponse("/", status_code=303)

    @app.post("/courses")
    def create_course(name: str = Form(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
        name = name.strip()[:120]
        if not name:
            return RedirectResponse("/", status_code=303)
        course = Course(user_id=user.id, name=name)
        db.add(course)
        db.commit()
        return RedirectResponse(f"/courses/{course.id}", status_code=303)

    def week_groups(course: Course) -> list[tuple[int | None, list[Source]]]:
        """Lectures by week, latest week first; ones without a week come last."""
        by_week: dict[int | None, list[Source]] = {}
        for source in course.sources:
            by_week.setdefault(source.week, []).append(source)
        order = sorted((w for w in by_week if w), reverse=True) + ([None] if None in by_week else [])
        return [(w, by_week[w]) for w in order]

    @app.get("/courses/{course_id}", response_class=HTMLResponse)
    def course_page(
        request: Request,
        course_id: int,
        tab: str = "material",
        user: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        course = own_course(db, user, course_id)
        course.touched_at = datetime.now(timezone.utc)
        db.commit()
        now = datetime.now(timezone.utc)
        due, fresh = srs.counts(db, user.id, course.id, now, config.NEW_PER_DAY, tz_offset(request))
        k = kind_counts(db, [course.id])[course.id]
        if tab not in ("material", "outline", "cards", "questions"):
            tab = "material"
        items = []
        if tab in ("cards", "questions"):
            kind = "card" if tab == "cards" else "question"
            items = list(
                db.scalars(select(Item).where(Item.course_id == course.id, Item.kind == kind).order_by(Item.id))
            )
        per_source = {
            sid: (n_cards, n_questions)
            for sid, n_cards, n_questions in db.execute(
                select(
                    Item.source_id,
                    func.count(Item.id).filter(Item.kind == "card"),
                    func.count(Item.id).filter(Item.kind == "question"),
                )
                .where(Item.course_id == course.id)
                .group_by(Item.source_id)
            )
        }
        return page(
            request,
            "course.html",
            user=user,
            nav=nav_context(db, user, now, tz_offset(request), course.id),
            course=course,
            tab=tab,
            due=due,
            fresh=fresh,
            n_cards=k["card"],
            n_questions=k["question"],
            learned=k["learned"],
            items=items,
            per_source=per_source,
            week_groups=week_groups(course),
            copies=library_copies(db, [course.id]).get(course.id, 0) if course.shared_at else 0,
            origin=library_origin(db, course),
            processing=any(s.status == "processing" for s in course.sources),
            can_generate=config.generation_configured() or generator is not None,
            accept=",".join(sorted(ingest.SUPPORTED)),
        )

    @app.post("/courses/{course_id}/rename")
    def rename_course(
        course_id: int, name: str = Form(...), user: User = Depends(current_user), db: Session = Depends(get_db)
    ):
        course = own_course(db, user, course_id)
        if name.strip():
            course.name = name.strip()[:120]
            db.commit()
        return RedirectResponse(f"/courses/{course.id}", status_code=303)

    @app.post("/courses/{course_id}/delete")
    def delete_course(course_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
        db.delete(own_course(db, user, course_id))
        db.commit()
        return RedirectResponse("/", status_code=303)

    async def store_material(
        db: Session, course: Course, files: list[UploadFile], text: str, title: str, background: BackgroundTasks,
        weeks: list[str] | None = None, paste_week: str = "",
    ) -> int:
        """Save dropped files and pasted text as sources and queue each for generation.

        The week comes from what the student set, else the file name, else the course's latest week.
        """
        created: list[Source] = []
        course.touched_at = datetime.now(timezone.utc)
        latest_week = db.scalar(select(func.max(Source.week)).where(Source.course_id == course.id))
        weeks = weeks or []

        def add(title: str, filename: str | None, body: str, error: str | None = None, week: int | None = None) -> None:
            if error is None and len(body) > config.MAX_SOURCE_CHARS:
                error = (
                    f"This is very long ({len(body):,} characters). Split it into chapters or "
                    "lectures and add them one at a time."
                )
            source = Source(
                course_id=course.id,
                title=title[:200],
                filename=filename,
                text="" if error else body,
                status="failed" if error else "processing",
                error=error,
                progress=None if error else "Queued",
                week=week,
            )
            db.add(source)
            created.append(source)

        for index, upload in enumerate(f for f in files if f.filename):
            name = Path(upload.filename).name
            week = parse_week(weeks[index] if index < len(weeks) else "") or ingest.week_from_name(name) or latest_week
            data = await upload.read(config.MAX_UPLOAD_BYTES + 1)
            if len(data) > config.MAX_UPLOAD_BYTES:
                add(ingest.title_from_filename(name), name, "", "This file is larger than 40 MB.", week)
                continue
            try:
                add(ingest.title_from_filename(name), name, ingest.extract_text(name, data), None, week)
            except ingest.IngestError as exc:
                add(ingest.title_from_filename(name), name, "", str(exc), week)

        pasted = text.strip()
        if pasted:
            heading = title.strip() or pasted.splitlines()[0][:60] or "Pasted notes"
            week = parse_week(paste_week) or ingest.week_from_name(heading) or latest_week
            if len(pasted) < 80:
                add(heading, None, "", "There's too little text here to make study material from.", week)
            else:
                add(heading, None, pasted, None, week)

        db.commit()
        for source in created:
            if source.status == "processing":
                background.add_task(process_source, source.id)
        return len(created)

    @app.post("/courses/{course_id}/sources")
    async def add_sources(
        course_id: int,
        background: BackgroundTasks,
        files: list[UploadFile] = [],
        text: str = Form(""),
        title: str = Form(""),
        user: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        course = own_course(db, user, course_id)
        await store_material(db, course, files, text, title, background)
        return RedirectResponse(f"/courses/{course.id}", status_code=303)

    def course_weeks(db: Session, nav: dict) -> dict[int, int]:
        """The latest week in each course: the default for a file whose name doesn't say."""
        ids = [c["id"] for c in nav["courses"]]
        if not ids:
            return {}
        return {
            cid: week
            for cid, week in db.execute(
                select(Source.course_id, func.max(Source.week)).where(Source.course_id.in_(ids)).group_by(Source.course_id)
            )
            if week
        }

    @app.get("/new", response_class=HTMLResponse)
    def new_material_page(
        request: Request,
        course: int | None = None,
        user: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        nav = nav_context(db, user, datetime.now(timezone.utc), tz_offset(request), "new")
        selected = course if any(c["id"] == course for c in nav["courses"]) else None
        return page(
            request,
            "new.html",
            user=user,
            nav=nav,
            selected=selected,
            error=None,
            course_weeks=course_weeks(db, nav),
            can_generate=config.generation_configured() or generator is not None,
            accept=",".join(sorted(ingest.SUPPORTED)),
        )

    @app.post("/new")
    async def new_material(
        request: Request,
        background: BackgroundTasks,
        course_id: str = Form(""),
        course_name: str = Form(""),
        files: list[UploadFile] = [],
        text: str = Form(""),
        title: str = Form(""),
        weeks: list[str] = Form([]),
        paste_week: str = Form(""),
        user: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        """One step from a file to study material: pick or name a course, drop, go."""
        has_material = bool(text.strip()) or any(f.filename for f in files)
        name = course_name.strip()[:120]
        course = None
        if course_id.isdigit():
            course = own_course(db, user, int(course_id))
        error = None
        if not has_material:
            error = "Add a file or paste some text first."
        elif course is None and not name:
            error = "Name the course this belongs to."
        if error:
            nav = nav_context(db, user, datetime.now(timezone.utc), tz_offset(request), "new")
            return page(
                request, "new.html", user=user, nav=nav, selected=course.id if course else None, error=error,
                course_weeks=course_weeks(db, nav),
                can_generate=config.generation_configured() or generator is not None,
                accept=",".join(sorted(ingest.SUPPORTED)),
            )
        if course is None:
            course = Course(user_id=user.id, name=name)
            db.add(course)
            db.flush()
        await store_material(db, course, files, text, title, background, weeks, paste_week)
        return RedirectResponse(f"/courses/{course.id}", status_code=303)

    @app.post("/sources/{source_id}/retry")
    def retry_source(
        source_id: int,
        background: BackgroundTasks,
        user: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        source = own_source(db, user, source_id)
        if source.status != "processing" and source.text:
            source.status, source.error, source.progress = "processing", None, "Queued"
            db.commit()
            background.add_task(process_source, source.id)
        return RedirectResponse(f"/courses/{source.course_id}", status_code=303)

    @app.post("/sources/{source_id}/delete")
    def delete_source(source_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
        source = own_source(db, user, source_id)
        course_id = source.course_id
        db.delete(source)
        db.commit()
        return RedirectResponse(f"/courses/{course_id}", status_code=303)

    @app.post("/sources/{source_id}/week")
    def set_source_week(
        source_id: int, week: str = Form(""), user: User = Depends(current_user), db: Session = Depends(get_db)
    ):
        source = own_source(db, user, source_id)
        source.week = parse_week(week)
        db.commit()
        return RedirectResponse(f"/courses/{source.course_id}", status_code=303)

    @app.get("/lectures/{source_id}", response_class=HTMLResponse)
    def lecture_page(request: Request, source_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
        source = own_source(db, user, source_id)
        now = datetime.now(timezone.utc)
        source.opened_at = now
        source.course.touched_at = now
        db.commit()
        tzo = tz_offset(request)
        due, fresh = srs.counts(db, user.id, source.course_id, now, config.NEW_PER_DAY, tzo, source.id)
        items = list(db.scalars(select(Item).where(Item.source_id == source.id).order_by(Item.id)))
        return page(
            request,
            "lecture.html",
            user=user,
            nav=nav_context(db, user, now, tzo, source.course_id),
            source=source,
            course=source.course,
            due=due + fresh,
            cards=[i for i in items if i.kind == "card"],
            questions=[i for i in items if i.kind == "question"],
        )

    @app.get("/study", response_class=HTMLResponse)
    def study_page(
        request: Request,
        course: int | None = None,
        lecture: int | None = None,
        mode: str = "due",
        user: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        source = own_source(db, user, lecture) if lecture is not None else None
        selected = source.course if source else own_course(db, user, course) if course is not None else None
        now = datetime.now(timezone.utc)
        if source:
            source.opened_at = now
            source.course.touched_at = now
            db.commit()
        return page(
            request,
            "study.html",
            user=user,
            nav=nav_context(db, user, now, tz_offset(request), selected.id if selected else "review"),
            course=selected,
            lecture=source,
            mode="practice" if mode == "practice" else "due",
            back=f"/lectures/{source.id}" if source else f"/courses/{selected.id}" if selected else "/",
        )

    # ---------------------------------------------------------------- library
    # Students share a course; others take their own copy. What is shared is the study
    # material that was made (outline, cards, questions), never the uploaded file or its text.

    def library_copies(db: Session, course_ids: list[int]) -> dict[int, int]:
        if not course_ids:
            return {}
        return dict(
            db.execute(
                select(Course.copied_from_id, func.count(Course.id))
                .where(Course.copied_from_id.in_(course_ids))
                .group_by(Course.copied_from_id)
            ).all()
        )

    def library_origin(db: Session, course: Course) -> dict | None:
        if course.copied_from_id is None:
            return None
        original = db.get(Course, course.copied_from_id)
        if original is None:
            return {"id": None, "name": None, "by": None}
        return {"id": original.id if original.shared_at else None, "name": original.name, "by": original.user.name}

    def shared_course(db: Session, user: User, course_id: int) -> Course:
        course = db.get(Course, course_id)
        if course is None or (course.shared_at is None and course.user_id != user.id):
            raise HTTPException(404, "That course isn't in the library.")
        return course

    @app.post("/courses/{course_id}/share")
    def share_course(
        course_id: int, description: str = Form(""), user: User = Depends(current_user), db: Session = Depends(get_db)
    ):
        course = own_course(db, user, course_id)
        has_material = any(s.status == "ready" for s in course.sources)
        if not course.is_sample and course.copied_from_id is None and has_material:
            course.shared_at = course.shared_at or datetime.now(timezone.utc)
            course.description = description.strip()[:600] or None
            db.commit()
        return RedirectResponse(f"/courses/{course.id}", status_code=303)

    @app.post("/courses/{course_id}/unshare")
    def unshare_course(course_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
        course = own_course(db, user, course_id)
        course.shared_at = None
        db.commit()
        return RedirectResponse(f"/courses/{course.id}", status_code=303)

    @app.get("/library", response_class=HTMLResponse)
    def library_page(request: Request, q: str = "", user: User = Depends(current_user), db: Session = Depends(get_db)):
        now = datetime.now(timezone.utc)
        q = q.strip()[:80]
        stmt = select(Course).where(Course.shared_at.is_not(None)).order_by(Course.shared_at.desc()).limit(60)
        if q:
            like = f"%{q}%"
            stmt = stmt.where(Course.name.ilike(like) | Course.description.ilike(like))
        courses = list(db.scalars(stmt))
        ids = [c.id for c in courses]
        counts = kind_counts(db, ids)
        copies = library_copies(db, ids)
        mine = dict(
            db.execute(
                select(Course.copied_from_id, Course.id).where(Course.user_id == user.id, Course.copied_from_id.in_(ids))
            ).all()
        ) if ids else {}
        shelf = [
            {"course": c, "cards": counts[c.id]["card"], "questions": counts[c.id]["question"],
             "lectures": sum(1 for s in c.sources if s.status == "ready"), "copies": copies.get(c.id, 0),
             "yours": c.user_id == user.id, "have": mine.get(c.id)}
            for c in courses
        ]
        return page(request, "library.html", user=user, nav=nav_context(db, user, now, tz_offset(request), "library"),
                    shelf=shelf, q=q)

    @app.get("/library/{course_id}", response_class=HTMLResponse)
    def library_course(request: Request, course_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
        course = shared_course(db, user, course_id)
        now = datetime.now(timezone.utc)
        k = kind_counts(db, [course.id])[course.id]
        sample_cards = list(db.scalars(select(Item).where(Item.course_id == course.id, Item.kind == "card").order_by(Item.id).limit(4)))
        sample_question = db.scalar(select(Item).where(Item.course_id == course.id, Item.kind == "question").order_by(Item.id).limit(1))
        have = db.scalar(select(Course.id).where(Course.user_id == user.id, Course.copied_from_id == course.id))
        return page(
            request, "library_course.html", user=user, nav=nav_context(db, user, now, tz_offset(request), "library"),
            course=course, n_cards=k["card"], n_questions=k["question"],
            lectures=[s for _, group in week_groups(course) for s in group if s.status == "ready"],
            sample_cards=sample_cards, sample_question=sample_question,
            copies=library_copies(db, [course.id]).get(course.id, 0), yours=course.user_id == user.id, have=have,
        )

    @app.post("/library/{course_id}/copy")
    def copy_from_library(course_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
        """Take a personal copy: same material, a fresh schedule, free to edit."""
        original = shared_course(db, user, course_id)
        if original.user_id == user.id or original.shared_at is None:
            return RedirectResponse(f"/courses/{original.id}", status_code=303)
        have = db.scalar(select(Course.id).where(Course.user_id == user.id, Course.copied_from_id == original.id))
        if have:
            return RedirectResponse(f"/courses/{have}", status_code=303)
        copy = Course(user_id=user.id, name=original.name, copied_from_id=original.id)
        db.add(copy)
        for source in original.sources:
            if source.status != "ready":
                continue
            twin = Source(
                course=copy, title=source.title, filename=None, text="", status="ready",
                summary=source.summary, outline=source.outline, week=source.week,
            )
            db.add(twin)
            for item in source.items:
                copy.items.append(Item(source=twin, kind=item.kind, topic=item.topic, payload=dict(item.payload)))
        db.commit()
        return RedirectResponse(f"/courses/{copy.id}", status_code=303)

    # ------------------------------------------------------------------ tests

    @app.get("/tests", response_class=HTMLResponse)
    def tests_page(
        request: Request,
        course: int | None = None,
        week: int | None = None,
        lecture: int | None = None,
        user: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        source = own_source(db, user, lecture) if lecture is not None else None
        return page(
            request, "tests.html",
            **tests_page_context(db, user, request, lecture=source, pre_course=course, pre_week=week),
        )

    @app.post("/tests")
    def create_test(
        request: Request,
        scope: list[str] = Form([]),
        lecture: str = Form(""),
        which: str = Form("all"),
        count: int = Form(20),
        mode: str = Form("tutor"),
        pace: int = Form(90),
        quick: str = Form(""),
        user: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        pool = question_pool(db, user)
        source = own_source(db, user, int(lecture)) if lecture.isdigit() else None
        if quick:
            which, count, mode = "all", QUICK_SIZE, "tutor"
            kind, _, rest = quick.partition(":")
            course_part, _, topic = rest.partition(":")
            if kind == "missed":
                chosen, label = [q for q in pool if q["status"] == "missed"], "Missed questions"
            elif kind == "recent":
                chosen, label = [q for q in pool if q["recent"]], "This week's lectures"
            elif kind == "topic" and course_part.isdigit():
                chosen, label = [q for q in pool if q["course"] == int(course_part) and q["topic"] == topic], topic
            else:
                chosen, label = list(pool), "Mixed block"
        elif source is not None:
            chosen = [q for q in pool if q["source"] == source.id]
            label = source.title
        else:
            wanted: dict[int, set[int]] = {}
            for value in scope:
                course_part, _, week_part = value.partition(":")
                if course_part.isdigit() and week_part.isdigit():
                    wanted.setdefault(int(course_part), set()).add(int(week_part))
            chosen = [q for q in pool if q["week"] in wanted.get(q["course"], ())]
            parts = []
            for course_id, weeks in wanted.items():
                course = own_course(db, user, course_id)
                every = {q["week"] for q in pool if q["course"] == course_id}
                named = week_ranges([w for w in weeks if w])
                parts.append(course.name if weeks >= every or not named else f"{course.name} · {named}")
            label = ", ".join(parts)
        if which in ("unseen", "missed"):
            chosen = [q for q in chosen if q["status"] == which]
        if not chosen:
            error = "Pick at least one course or week." if not (scope or source or quick) else "No questions match that yet."
            return page(request, "tests.html", **tests_page_context(db, user, request, lecture=source, error=error))
        random.shuffle(chosen)
        if count > 0:
            chosen = chosen[: min(count, 200)]
        mode = "timed" if mode == "timed" else "tutor"
        test = Test(
            user_id=user.id,
            label=(label or "Test")[:200],
            mode=mode,
            seconds=len(chosen) * max(30, min(pace, 300)) if mode == "timed" else None,
            item_ids=[q["id"] for q in chosen],
            answers={},
            total=len(chosen),
        )
        db.add(test)
        db.commit()
        return RedirectResponse(f"/tests/{test.id}", status_code=303)

    @app.get("/tests/{test_id}", response_class=HTMLResponse)
    def test_page(request: Request, test_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
        test = own_test(db, user, test_id)
        now = datetime.now(timezone.utc)
        if test.finished_at is None and test.seconds and now >= test.started_at + timedelta(seconds=test.seconds):
            finish_test(db, test, now)
            db.commit()
        nav = nav_context(db, user, now, tz_offset(request), "tests")
        if test.finished_at is None:
            return page(request, "test.html", user=user, nav=nav, test=test)
        items = {i.id: i for i in db.scalars(select(Item).where(Item.id.in_(test.item_ids)))}
        rows = []
        for item_id in test.item_ids:
            item = items.get(item_id)
            if item is None:
                continue
            chosen = (test.answers or {}).get(str(item_id))
            rows.append({"item": item, "chosen": chosen, "right": chosen == item.payload["answer"]})
        taken = test.finished_at - test.started_at
        return page(
            request, "result.html", user=user, nav=nav, test=test, rows=rows,
            percent=round(100 * (test.correct or 0) / test.total) if test.total else 0,
            missed=sum(1 for r in rows if not r["right"]),
            minutes=max(1, round(taken.total_seconds() / 60)),
        )

    @app.post("/tests/{test_id}/redo")
    def redo_test(test_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
        """A new tutor-mode test from the questions missed or skipped in this one."""
        test = own_test(db, user, test_id)
        items = {i.id: i for i in db.scalars(select(Item).where(Item.id.in_(test.item_ids)))}
        missed = [
            i for i in test.item_ids
            if i in items and (test.answers or {}).get(str(i)) != items[i].payload["answer"]
        ]
        if test.finished_at is None or not missed:
            return RedirectResponse(f"/tests/{test.id}", status_code=303)
        again = Test(
            user_id=user.id, label=f"Missed from: {test.label}"[:200], mode="tutor", item_ids=missed, answers={},
            total=len(missed),
        )
        db.add(again)
        db.commit()
        return RedirectResponse(f"/tests/{again.id}", status_code=303)

    @app.post("/tests/{test_id}/delete")
    def delete_test(test_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
        db.delete(own_test(db, user, test_id))
        db.commit()
        return RedirectResponse("/tests", status_code=303)

    # -------------------------------------------------------------------- API

    @app.get("/api/queue")
    def api_queue(
        request: Request,
        course: int | None = None,
        lecture: int | None = None,
        mode: str = "due",
        count: int = 10,
        user: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        if lecture is not None:
            course = own_source(db, user, lecture).course_id
        if course is not None:
            own_course(db, user, course)
        now = datetime.now(timezone.utc)
        if mode == "practice":
            stmt = (
                select(Item)
                .join(Course)
                .where(Course.user_id == user.id, Item.kind == "question", Item.suspended.is_(False))
            )
            if course is not None:
                stmt = stmt.where(Item.course_id == course)
            pool = list(db.scalars(stmt))
            random.shuffle(pool)
            items = pool[: max(1, min(count, 50))]
        else:
            items = srs.build_queue(db, user.id, course, now, config.NEW_PER_DAY, tz_offset(request), lecture)
        upcoming = None
        if not items and mode != "practice":
            stmt = select(func.min(Item.due)).join(Course).where(Course.user_id == user.id, Item.state != "new")
            if course is not None:
                stmt = stmt.where(Item.course_id == course)
            if lecture is not None:
                stmt = stmt.where(Item.source_id == lecture)
            nxt = db.scalar(stmt)
            if nxt is not None:
                # SQLite hands back func.min() of a datetime column as text.
                if isinstance(nxt, str):
                    nxt = datetime.fromisoformat(nxt)
                if nxt.tzinfo is None:
                    nxt = nxt.replace(tzinfo=timezone.utc)
                upcoming = srs.humanize(nxt - now)
        return {"items": [item_json(i, now) for i in items], "next": upcoming}

    @app.post("/api/items/{item_id}/review")
    def api_review(item_id: int, body: ReviewIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
        item = own_item(db, user, item_id)
        now = datetime.now(timezone.utc)
        correct = None
        if item.kind == "question":
            if body.choice is None or not 0 <= body.choice < len(item.payload["choices"]):
                raise HTTPException(422, "choice is required for a question")
            correct = body.choice == item.payload["answer"]
            rating = srs.AGAIN if not correct else srs.HARD if body.unsure else srs.GOOD
        else:
            if body.rating not in (srs.AGAIN, srs.HARD, srs.GOOD, srs.EASY):
                raise HTTPException(422, "rating must be 1-4 for a card")
            rating = body.rating
        db.add(Review(user_id=user.id, item_id=item.id, rating=rating, correct=correct, practice=body.practice))
        result = {"correct": correct, "rating": rating, "requeue": False, "next": None, "preview": None}
        if not body.practice:
            until = srs.apply_review(item, rating, now)
            result["requeue"] = until <= srs.SAME_SESSION
            result["next"] = srs.humanize(until)
            result["preview"] = srs.preview(item, now)
        db.commit()
        return result

    @app.put("/api/items/{item_id}")
    def api_edit_item(item_id: int, body: ItemEdit, user: User = Depends(current_user), db: Session = Depends(get_db)):
        """Fix a card or question in place. Its schedule is left alone."""
        item = own_item(db, user, item_id)
        if item.kind == "card":
            if not (body.front and body.front.strip() and body.back and body.back.strip()):
                raise HTTPException(422, "A card needs a front and a back.")
            item.payload = {**item.payload, "front": body.front.strip(), "back": body.back.strip()}
        else:
            choices = [c for c in (body.choices or []) if c.text.strip()]
            if not (body.stem and body.stem.strip()) or len(choices) < 2 or len(choices) != len(body.choices or []):
                raise HTTPException(422, "A question needs a stem and text for every option.")
            if body.answer is None or not 0 <= body.answer < len(choices):
                raise HTTPException(422, "Pick which option is correct.")
            item.payload = {
                **item.payload,
                "stem": body.stem.strip(),
                "choices": [{"text": c.text.strip(), "why": c.why.strip()} for c in choices],
                "answer": body.answer,
                "explanation": (body.explanation or "").strip(),
            }
        if body.topic is not None:
            item.topic = body.topic.strip()[:160]
        db.commit()
        return {"ok": True, "payload": item.payload, "topic": item.topic}

    @app.post("/api/items/{item_id}/delete")
    def api_delete_item(item_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
        db.delete(own_item(db, user, item_id))
        db.commit()
        return {"ok": True}

    @app.get("/api/tests/{test_id}")
    def api_test(test_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
        test = own_test(db, user, test_id)
        now = datetime.now(timezone.utc)
        items = {i.id: i for i in db.scalars(select(Item).where(Item.id.in_(test.item_ids)))}
        left = None
        if test.seconds:
            left = max(0, int((test.started_at + timedelta(seconds=test.seconds) - now).total_seconds()))
        return {
            "id": test.id,
            "mode": test.mode,
            "finished": test.finished_at is not None,
            "secondsLeft": left,
            "answers": test.answers or {},
            "items": [
                {"id": i, "topic": items[i].topic, "course": items[i].course.name, "kind": "question",
                 "payload": items[i].payload}
                for i in test.item_ids if i in items
            ],
        }

    @app.post("/api/tests/{test_id}/answer")
    def api_test_answer(
        test_id: int, body: TestAnswer, user: User = Depends(current_user), db: Session = Depends(get_db)
    ):
        test = own_test(db, user, test_id)
        if test.finished_at is not None:
            raise HTTPException(409, "This test is finished.")
        if body.item not in test.item_ids:
            raise HTTPException(404, "That question isn't in this test.")
        item = own_item(db, user, body.item)
        key = str(body.item)
        answers = dict(test.answers or {})
        if body.choice is None:
            answers.pop(key, None)
        else:
            if not 0 <= body.choice < len(item.payload["choices"]):
                raise HTTPException(422, "No such option.")
            if test.mode == "tutor":
                if key in answers:  # the explanation has been shown; the first answer stands
                    return {"ok": True}
                right = body.choice == item.payload["answer"]
                db.add(
                    Review(user_id=user.id, item_id=item.id, rating=srs.GOOD if right else srs.AGAIN,
                           correct=right, practice=True)
                )
            answers[key] = body.choice
        test.answers = answers
        db.commit()
        return {"ok": True}

    @app.post("/api/tests/{test_id}/finish")
    def api_test_finish(test_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
        test = own_test(db, user, test_id)
        finish_test(db, test, datetime.now(timezone.utc))
        db.commit()
        return {"url": f"/tests/{test.id}"}

    @app.get("/api/courses/{course_id}/status")
    def api_course_status(course_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
        course = own_course(db, user, course_id)
        return {
            "sources": [
                {"id": s.id, "status": s.status, "progress": s.progress, "error": s.error} for s in course.sources
            ]
        }

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    return app


def _recalled():
    """A review counts as recalled if the question was right or the card wasn't forgotten."""
    from sqlalchemy import and_, or_

    return or_(Review.correct.is_(True), and_(Review.correct.is_(None), Review.rating > 1))


def app_factory() -> FastAPI:
    logging.basicConfig(level=logging.INFO)
    return create_app()
