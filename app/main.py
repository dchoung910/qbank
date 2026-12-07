"""QBank web app: pages, JSON endpoints and the background generation job."""

from __future__ import annotations

import logging
import random
import re
from datetime import datetime, timedelta, timezone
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
from .models import Base, Course, Item, Review, Source, User, make_engine, make_session_factory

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

    def page(request: Request, template: str, /, **context) -> HTMLResponse:
        return templates.TemplateResponse(request, template, context)

    def item_json(item: Item, now: datetime) -> dict:
        return {
            "id": item.id,
            "kind": item.kind,
            "topic": item.topic,
            "course": item.course.name,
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
                 "fresh": fresh, **k, "total": k["card"] + k["question"]}
            )
        due_all, fresh_all = srs.counts(db, user.id, None, now, config.NEW_PER_DAY, tzo)
        return {"courses": rows, "due": due_all + fresh_all, "due_only": due_all, "fresh": fresh_all, "active": active}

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
        hour = (now - timedelta(minutes=tzo)).hour
        greeting = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
        return page(
            request,
            "home.html",
            user=user,
            nav=nav,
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
            last14=last14,
            today=(now - timedelta(minutes=tzo)).strftime("%a, %b %-d, %Y"),
        )

    @app.post("/courses")
    def create_course(name: str = Form(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
        name = name.strip()[:120]
        if not name:
            return RedirectResponse("/", status_code=303)
        course = Course(user_id=user.id, name=name)
        db.add(course)
        db.commit()
        return RedirectResponse(f"/courses/{course.id}", status_code=303)

    @app.get("/courses/{course_id}", response_class=HTMLResponse)
    def course_page(
        request: Request,
        course_id: int,
        tab: str = "material",
        user: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        course = own_course(db, user, course_id)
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
        db: Session, course: Course, files: list[UploadFile], text: str, title: str, background: BackgroundTasks
    ) -> int:
        """Save dropped files and pasted text as sources and queue each for generation."""
        created: list[Source] = []

        def add(title: str, filename: str | None, body: str, error: str | None = None) -> None:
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
            )
            db.add(source)
            created.append(source)

        for upload in files:
            if not upload.filename:
                continue
            name = Path(upload.filename).name
            data = await upload.read(config.MAX_UPLOAD_BYTES + 1)
            if len(data) > config.MAX_UPLOAD_BYTES:
                add(ingest.title_from_filename(name), name, "", "This file is larger than 40 MB.")
                continue
            try:
                add(ingest.title_from_filename(name), name, ingest.extract_text(name, data))
            except ingest.IngestError as exc:
                add(ingest.title_from_filename(name), name, "", str(exc))

        pasted = text.strip()
        if pasted:
            heading = title.strip() or pasted.splitlines()[0][:60] or "Pasted notes"
            if len(pasted) < 80:
                add(heading, None, "", "There's too little text here to make study material from.")
            else:
                add(heading, None, pasted)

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
                can_generate=config.generation_configured() or generator is not None,
                accept=",".join(sorted(ingest.SUPPORTED)),
            )
        if course is None:
            course = Course(user_id=user.id, name=name)
            db.add(course)
            db.flush()
        await store_material(db, course, files, text, title, background)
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

    @app.get("/study", response_class=HTMLResponse)
    def study_page(
        request: Request,
        course: int | None = None,
        mode: str = "due",
        user: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
        selected = own_course(db, user, course) if course is not None else None
        return page(
            request,
            "study.html",
            user=user,
            course=selected,
            mode="practice" if mode == "practice" else "due",
            back=f"/courses/{selected.id}" if selected else "/",
        )

    # -------------------------------------------------------------------- API

    @app.get("/api/queue")
    def api_queue(
        request: Request,
        course: int | None = None,
        mode: str = "due",
        count: int = 10,
        user: User = Depends(current_user),
        db: Session = Depends(get_db),
    ):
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
            items = srs.build_queue(db, user.id, course, now, config.NEW_PER_DAY, tz_offset(request))
        upcoming = None
        if not items and mode != "practice":
            stmt = select(func.min(Item.due)).join(Course).where(Course.user_id == user.id, Item.state != "new")
            if course is not None:
                stmt = stmt.where(Item.course_id == course)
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
