import html
import re

NOTES = "The inferior gluteal nerve supplies gluteus maximus, the main extensor of the flexed hip. " * 4


def course_id(resp):
    return int(re.search(r"/courses/(\d+)", resp.headers["location"]).group(1))


def new_course(client, name="Musculoskeletal"):
    return course_id(client.post("/courses", data={"name": name}, follow_redirects=False))


def test_pages_require_sign_in(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert client.get("/api/queue").status_code == 401


def test_signup_validates(client):
    r = client.post("/signup", data={"name": "Ada", "email": "nope", "password": "longenough"})
    assert "doesn't look like an email" in html.unescape(r.text)
    r = client.post("/signup", data={"name": "Ada", "email": "a@b.co", "password": "short"})
    assert "at least 8" in r.text


def test_signup_login_logout(signed_in):
    client = signed_in
    home = client.get("/")
    assert home.status_code == 200 and "Ada" in home.text
    assert "Sample: Gluteal region" in home.text
    client.post("/logout")
    assert client.get("/", follow_redirects=False).status_code == 303
    bad = client.post("/login", data={"email": "ada@example.com", "password": "wrong"})
    assert "don't match" in html.unescape(bad.text)
    ok = client.post("/login", data={"email": "ADA@example.com", "password": "correct horse"}, follow_redirects=False)
    assert ok.status_code == 303
    dup = client.post("/signup", data={"name": "Ada", "email": "ada@example.com", "password": "another one"})
    assert "already an account" in dup.text


def test_paste_makes_questions_and_outline(signed_in):
    client = signed_in
    cid = new_course(client)
    r = client.post(f"/courses/{cid}/sources", data={"title": "Gluteal nerves", "text": NOTES}, follow_redirects=False)
    assert r.status_code == 303
    status = client.get(f"/api/courses/{cid}/status").json()["sources"]
    assert [s["status"] for s in status] == ["ready"]
    page = client.get(f"/courses/{cid}")
    assert "4 questions" in page.text and "card" not in page.text.lower().replace("course-card", "")
    outline = client.get(f"/courses/{cid}?tab=outline").text
    assert "A test summary." in outline and "Point <strong>two</strong>" in outline
    assert "Option C" in client.get(f"/courses/{cid}?tab=questions").text


def test_file_upload_and_bad_file(signed_in):
    client = signed_in
    cid = new_course(client)
    client.post(
        f"/courses/{cid}/sources",
        files=[("files", ("week_4-notes.txt", NOTES.encode(), "text/plain")), ("files", ("pic.png", b"png", "image/png"))],
    )
    sources = {s["status"]: s for s in client.get(f"/api/courses/{cid}/status").json()["sources"]}
    assert set(sources) == {"ready", "failed"}
    assert "isn't supported" in sources["failed"]["error"]
    assert "week 4 notes" in client.get(f"/courses/{cid}").text


def test_study_queue_and_reviews(signed_in):
    client = signed_in
    cid = new_course(client)
    client.post(f"/courses/{cid}/sources", data={"text": NOTES})
    queue = client.get(f"/api/queue?course={cid}").json()["items"]
    assert len(queue) == 4
    assert {i["kind"] for i in queue} == {"question"}

    # Sure and right: back in the same sitting once, then gone until another day.
    first = queue[0]
    r = client.post(f"/api/items/{first['id']}/review", json={"choice": 2}).json()
    assert r["correct"] is True and r["rating"] == 3 and r["requeue"] is True
    r = client.post(f"/api/items/{first['id']}/review", json={"choice": 2}).json()
    assert r["requeue"] is False and r["next"].endswith(("day", "days"))

    question = queue[1]
    assert client.post(f"/api/items/{question['id']}/review", json={"rating": 3}).status_code == 422
    wrong = client.post(f"/api/items/{question['id']}/review", json={"choice": 0}).json()
    assert wrong["correct"] is False and wrong["rating"] == 1 and wrong["requeue"] is True
    right = client.post(f"/api/items/{question['id']}/review", json={"choice": 2, "unsure": True}).json()
    assert right["correct"] is True and right["rating"] == 2

    # The question that was answered right twice is no longer in today's queue.
    ids = [i["id"] for i in client.get(f"/api/queue?course={cid}").json()["items"]]
    assert first["id"] not in ids
    home = client.get("/").text
    assert "3 of 4 answers" in home  # one wrong answer out of four reviews


def test_practice_does_not_reschedule(signed_in):
    client = signed_in
    cid = new_course(client)
    client.post(f"/courses/{cid}/sources", data={"text": NOTES})
    items = client.get(f"/api/queue?course={cid}&mode=practice").json()["items"]
    assert len(items) == 4
    r = client.post(f"/api/items/{items[0]['id']}/review", json={"choice": 2, "practice": True}).json()
    assert r["correct"] is True and r["next"] is None
    again = client.get(f"/api/queue?course={cid}").json()["items"]
    assert any(i["id"] == items[0]["id"] and i["isNew"] for i in again)


def test_daily_new_limit(signed_in, monkeypatch):
    from app import config

    monkeypatch.setattr(config, "NEW_PER_DAY", 2)
    client = signed_in
    cid = new_course(client)
    client.post(f"/courses/{cid}/sources", data={"text": NOTES})
    queue = client.get(f"/api/queue?course={cid}").json()["items"]
    assert len(queue) == 2
    for item in queue:
        client.post(f"/api/items/{item['id']}/review", json={"choice": 2})
        client.post(f"/api/items/{item['id']}/review", json={"choice": 2})
    empty = client.get(f"/api/queue?course={cid}").json()
    assert empty["items"] == [] and empty["next"]


def test_users_cannot_touch_each_others_data(client):
    client.post("/signup", data={"name": "Ada", "email": "ada@example.com", "password": "correct horse"})
    cid = new_course(client)
    client.post(f"/courses/{cid}/sources", data={"text": NOTES})
    item_id = client.get(f"/api/queue?course={cid}").json()["items"][0]["id"]
    client.post("/logout")
    client.post("/signup", data={"name": "Bo", "email": "bo@example.com", "password": "correct horse"})
    assert client.get(f"/courses/{cid}").status_code == 404
    assert client.get(f"/api/queue?course={cid}").status_code == 404
    assert client.post(f"/api/items/{item_id}/review", json={"rating": 3}).status_code == 404
    assert client.post(f"/api/items/{item_id}/delete").status_code == 404
    assert client.post(f"/courses/{cid}/delete", follow_redirects=False).status_code == 404


def test_delete_source_removes_its_items(signed_in):
    client = signed_in
    cid = new_course(client)
    client.post(f"/courses/{cid}/sources", data={"text": NOTES})
    sid = client.get(f"/api/courses/{cid}/status").json()["sources"][0]["id"]
    client.post(f"/sources/{sid}/delete")
    assert client.get(f"/api/queue?course={cid}").json()["items"] == []
    client.post(f"/courses/{cid}/delete")
    assert client.get(f"/courses/{cid}").status_code == 404


def test_generation_failure_is_shown_and_can_be_retried(tmp_path):
    from fastapi.testclient import TestClient

    from app.generate import GenerationError
    from app.main import create_app
    from tests.conftest import fake_generator

    calls = {"n": 0}

    def flaky(title, text, progress):
        calls["n"] += 1
        if calls["n"] == 1:
            raise GenerationError("The Claude API is rate-limiting requests. Try again in a minute.")
        return fake_generator(title, text, progress)

    app = create_app(f"sqlite:///{tmp_path / 'flaky.db'}", generator=flaky)
    with TestClient(app) as client:
        client.post("/signup", data={"name": "Ada", "email": "ada@example.com", "password": "correct horse"})
        cid = new_course(client)
        client.post(f"/courses/{cid}/sources", data={"text": NOTES})
        source = client.get(f"/api/courses/{cid}/status").json()["sources"][0]
        assert source["status"] == "failed" and "rate-limiting" in source["error"]
        assert "Retry" in client.get(f"/courses/{cid}").text
        client.post(f"/sources/{source['id']}/retry")
        assert client.get(f"/api/courses/{cid}/status").json()["sources"][0]["status"] == "ready"


def test_new_material_creates_the_course_in_one_step(signed_in):
    client = signed_in
    assert "Drop study material" in client.get("/new").text
    r = client.post("/new", data={"course_name": "Renal", "text": NOTES}, follow_redirects=False)
    cid = course_id(r)
    assert "Renal" in client.get(f"/courses/{cid}").text
    assert len(client.get(f"/api/queue?course={cid}").json()["items"]) == 4
    # Adding to an existing course, and the two things that can be missing.
    r = client.post("/new", data={"course_id": str(cid), "text": NOTES}, follow_redirects=False)
    assert course_id(r) == cid
    assert "Add a file or paste" in client.post("/new", data={"course_id": str(cid)}).text
    assert "Name the course" in client.post("/new", data={"text": NOTES}).text


def test_edit_question(signed_in):
    client = signed_in
    cid = new_course(client)
    client.post(f"/courses/{cid}/sources", data={"text": NOTES})
    items = client.get(f"/api/queue?course={cid}").json()["items"]
    question = items[0]

    choices = [{"text": f"Choice {n}", "why": "because"} for n in range(5)]
    body = {"stem": "New stem?", "choices": choices, "answer": 4, "explanation": "New."}
    saved = client.put(f"/api/items/{question['id']}", json=body).json()["payload"]
    assert saved["answer"] == 4 and saved["difficulty"] == "medium" and saved["stem"] == "New stem?"
    assert client.post(f"/api/items/{question['id']}/review", json={"choice": 4}).json()["correct"] is True
    assert client.put(f"/api/items/{question['id']}", json={**body, "answer": 9}).status_code == 422

    page = client.get(f"/courses/{cid}?tab=questions").text
    assert "New stem?" in page and "data-edit=" in page


LONG = "The superior gluteal nerve supplies gluteus medius and minimus. " * 6


def test_weeks_come_from_the_name_then_the_course(signed_in):
    c = signed_in
    c.post("/courses", data={"name": "MSK"})
    c.post("/courses/2/sources", files=[("files", ("Week_4-hip.txt", LONG.encode(), "text/plain"))])
    c.post("/courses/2/sources", files=[("files", ("knee.txt", LONG.encode(), "text/plain"))])
    c.post("/new", data={"course_id": "2", "weeks": ["7"]},
           files=[("files", ("wk2 ankle.txt", LONG.encode(), "text/plain"))])
    page = html.unescape(c.get("/courses/2").text)
    assert "Week 4" in page and "Week 7" in page and "Week 2" not in page.replace("Week 2-", "")
    status = c.get("/api/courses/2/status").json()["sources"]
    assert len(status) == 3
    # the unnamed file follows the course's latest week, and a week can be changed afterwards
    c.post(f"/sources/{status[1]['id']}/week", data={"week": "9"})
    assert "Week 9" in c.get("/courses/2").text


def test_lecture_page_counts_as_recent_and_scopes_study(signed_in):
    c = signed_in
    c.post("/courses", data={"name": "MSK"})
    c.post("/courses/2/sources", data={"title": "Hip joint", "text": LONG})
    c.post("/courses/2/sources", data={"title": "Knee joint", "text": LONG})
    sid = c.get("/api/courses/2/status").json()["sources"][0]["id"]
    r = c.get(f"/lectures/{sid}")
    assert r.status_code == 200 and "Hip joint" in r.text
    side = c.get("/").text
    assert side.index("Hip joint") < side.index("Knee joint")  # opened last, so listed first
    queue = c.get(f"/api/queue?lecture={sid}").json()["items"]
    assert len(queue) == 4
    assert c.get(f"/study?lecture={sid}").status_code == 200


def test_tutor_test_logs_answers_without_rescheduling(signed_in):
    c = signed_in
    r = c.post("/tests", data={"scope": ["1:1"], "count": "0", "mode": "tutor"}, follow_redirects=False)
    assert r.status_code == 303
    url = r.headers["location"]
    data = c.get("/api" + url).json()
    assert data["mode"] == "tutor" and len(data["items"]) == 6 and data["secondsLeft"] is None
    first, second = data["items"][0], data["items"][1]
    c.post(f"/api{url}/answer", json={"item": first["id"], "choice": first["payload"]["answer"]})
    c.post(f"/api{url}/answer", json={"item": first["id"], "choice": 0 if first["payload"]["answer"] else 1})
    c.post(f"/api{url}/answer", json={"item": second["id"], "choice": 0 if second["payload"]["answer"] else 1})
    assert c.post(f"/api{url}/finish").json()["url"] == url
    page = html.unescape(c.get(url).text)
    assert "1 of 6 correct" in page and "Redo the 5 you missed" in page
    # still new: tests don't touch the schedule
    assert sum(1 for i in c.get("/api/queue").json()["items"] if i["kind"] == "question" and i["isNew"]) >= 1
    again = c.post(url + "/redo", follow_redirects=False).headers["location"]
    assert len(c.get("/api" + again).json()["items"]) == 5
    # "missed last time" now finds the one answered wrong
    r = c.post("/tests", data={"scope": ["1:1"], "which": "missed", "count": "0"}, follow_redirects=False)
    assert len(c.get("/api" + r.headers["location"]).json()["items"]) == 1


def test_timed_test_and_empty_scope(signed_in):
    c = signed_in
    r = c.post("/tests", data={"scope": [], "mode": "timed"})
    assert "Pick at least one course or week" in r.text
    r = c.post("/tests", data={"scope": ["1:1"], "count": "10", "mode": "timed"}, follow_redirects=False)
    url = r.headers["location"]
    data = c.get("/api" + url).json()
    assert data["mode"] == "timed" and 0 < data["secondsLeft"] <= 540
    item = data["items"][0]
    c.post(f"/api{url}/answer", json={"item": item["id"], "choice": 0})
    c.post(f"/api{url}/answer", json={"item": item["id"], "choice": item["payload"]["answer"]})  # may change
    assert "Getting your test ready" in c.get(url).text
    c.post(f"/api{url}/finish")
    assert "1 of 6 correct" in html.unescape(c.get(url).text)
    assert c.post(f"/api{url}/answer", json={"item": item["id"], "choice": 0}).status_code == 409
    assert "17%" in c.get("/tests").text


def test_tests_are_private(client):
    client.post("/signup", data={"name": "A", "email": "a@example.com", "password": "correct horse"})
    url = client.post("/tests", data={"scope": ["1:1"]}, follow_redirects=False).headers["location"]
    client.post("/logout")
    client.post("/signup", data={"name": "B", "email": "b@example.com", "password": "correct horse"})
    assert client.get(url).status_code == 404
    assert client.get("/api" + url).status_code == 404


def test_library_share_copy_and_privacy(client):
    c = client
    c.post("/signup", data={"name": "Maya", "email": "maya@example.com", "password": "correct horse"})
    c.post("/courses", data={"name": "Renal block"})
    c.post("/courses/2/sources", data={"title": "Week 3 nephron", "text": LONG})
    main = lambda url: html.unescape(c.get(url).text).split("<main")[1]
    assert "Renal block" not in main("/library")
    c.post("/courses/1/share")  # the sample course can't be shared
    c.post("/courses/2/share", data={"description": "Year 1 renal"})
    assert "Shared with other students" in c.get("/courses/2").text
    c.post("/logout")

    c.post("/signup", data={"name": "Omar", "email": "omar@example.com", "password": "correct horse"})
    shelf = main("/library")
    assert "Renal block" in shelf and "Shared by Maya" in shelf and "Sample: Gluteal" not in shelf
    assert "Renal block" in main("/library?q=renal") and "Renal block" not in main("/library?q=cardio")
    detail = c.get("/library/2").text
    assert "Week 3 nephron" in detail and "superior gluteal nerve supplies" not in detail  # no source text
    assert c.get("/courses/2").status_code == 404  # the original stays private
    r = c.post("/library/2/copy", follow_redirects=False)
    mine = r.headers["location"]
    page = html.unescape(c.get(mine).text)
    assert "4 questions" in page and "Copied from" in page and "Week 3" in page
    assert c.post("/library/2/copy", follow_redirects=False).headers["location"] == mine  # only one copy
    assert len(c.get("/api/queue?course=" + mine.rsplit("/", 1)[1]).json()["items"]) == 4
    c.post(mine + "/share")  # copies can't be re-shared
    assert main("/library").count("Shared by") == 1
    c.post("/logout")

    c.post("/login", data={"email": "maya@example.com", "password": "correct horse"})
    assert "Shared · 1 copy" in c.get("/courses/2").text
    c.post("/courses/2/unshare")
    c.post("/logout")
    c.post("/login", data={"email": "omar@example.com", "password": "correct horse"})
    assert c.get("/library/2").status_code == 404
    assert c.get(mine).status_code == 200  # a copy already taken is kept


def test_home_widgets_can_be_arranged(signed_in):
    client = signed_in
    order = lambda page: re.findall(r'data-widget="(\w+)"', page)
    first = client.get("/").text
    assert order(first)[:2] == ["calendar", "progress"] and 'class="widget w-calendar wide"' in first

    r = client.put("/api/home", json={"order": ["progress", "bogus", "calendar"], "hidden": ["weak", "bogus"], "wide": ["progress"]})
    assert r.status_code == 200
    saved = r.json()
    assert saved["order"][:2] == ["progress", "calendar"] and "bogus" not in saved["order"] and len(saved["order"]) == 4
    assert saved["hidden"] == ["weak"] and saved["wide"] == ["progress"]

    page = client.get("/").text
    assert order(page)[:2] == ["progress", "calendar"]
    assert 'class="widget w-progress wide"' in page and 'class="widget w-calendar wide"' not in page
    assert re.search(r'data-widget="weak"[^>]*hidden', page)

    assert client.post("/home/reset", follow_redirects=False).status_code == 303
    assert order(client.get("/").text)[:2] == ["calendar", "progress"]


def test_home_layout_needs_sign_in(client):
    assert client.put("/api/home", json={"order": []}).status_code == 401


def test_exam_dates_on_the_calendar(signed_in):
    client = signed_in
    assert client.post("/api/events", json={"title": "  ", "day": "2030-05-01"}).status_code == 422
    assert client.post("/api/events", json={"title": "Final", "day": "soon"}).status_code == 422
    made = client.post("/api/events", json={"title": " Anatomy final ", "day": "2030-05-01", "kind": "exam"}).json()
    assert made["title"] == "Anatomy final" and made["day"] == "2030-05-01" and made["kind"] == "exam"
    odd = client.post("/api/events", json={"title": "Elective form", "day": "2030-04-01", "kind": "nonsense"}).json()
    assert odd["kind"] == "other"

    page = html.unescape(client.get("/").text)
    data = re.search(r'id="cal-data">(.*?)</script>', page, re.S).group(1)
    assert data.index("Elective form") < data.index("Anatomy final")  # soonest first

    assert client.post(f"/api/events/{made['id']}/delete").json() == {"ok": True}
    assert "Anatomy final" not in client.get("/").text
    assert client.post(f"/api/events/{made['id']}/delete").status_code == 404


def test_exam_dates_are_private(client):
    client.post("/signup", data={"name": "Ada", "email": "ada@example.com", "password": "correct horse"})
    mine = client.post("/api/events", json={"title": "Ada's viva", "day": "2030-05-01"}).json()
    client.post("/logout")
    assert client.post("/api/events", json={"title": "x", "day": "2030-05-01"}).status_code == 401
    client.post("/signup", data={"name": "Bo", "email": "bo@example.com", "password": "correct horse"})
    assert "Ada's viva" not in html.unescape(client.get("/").text)
    assert client.post(f"/api/events/{mine['id']}/delete").status_code == 404


def test_courses_sort_by_recent_and_by_choice(signed_in):
    client = signed_in
    side = lambda: re.findall(r'class="side-link side-course tone-\d" href="/courses/(\d+)"', client.get("/tests").text)
    zoo = new_course(client, "Zoology")
    anat = new_course(client, "Anatomy")
    assert side()[0] == str(anat)  # newest first until something is opened
    client.get(f"/courses/{zoo}")
    assert side()[0] == str(zoo)  # opening a course brings it to the top
    client.cookies.set("csort", "name")
    assert side()[0] == str(anat)
    # A course keeps its own colour however the list is sorted.
    tone = lambda cid: re.search(rf'side-course tone-(\d)" href="/courses/{cid}"', client.get("/tests").text).group(1)
    before = (tone(zoo), tone(anat))
    assert before[0] != before[1]
    client.cookies.set("csort", "recent")
    assert (tone(zoo), tone(anat)) == before
    page = client.get("/").text
    assert "Recent</p>" not in page and 'id="search"' in page and 'class="top-nav"' in page


def test_quick_tests_and_history(signed_in):
    c = signed_in
    page = html.unescape(c.get("/tests").text)
    assert "Quick tests" in page and "Mixed block" in page and "Pick up where you stopped" not in page
    url = c.post("/tests", data={"quick": "mixed"}, follow_redirects=False).headers["location"]
    data = c.get("/api" + url).json()
    assert data["mode"] == "tutor" and len(data["items"]) == 6
    assert "Pick up where you stopped" in html.unescape(c.get("/tests").text)
    first, *rest = data["items"]
    c.post(f"/api{url}/answer", json={"item": first["id"], "choice": (first["payload"]["answer"] + 1) % 4})
    for item in rest:
        c.post(f"/api{url}/answer", json={"item": item["id"], "choice": item["payload"]["answer"]})
    c.post(f"/api{url}/finish")
    page = html.unescape(c.get("/tests").text)
    assert "Tests finished" in page and "83%" in page and "Redo 1 missed" in page
    assert "Pick up where you stopped" not in page
    missed = c.post("/tests", data={"quick": "missed"}, follow_redirects=False).headers["location"]
    items = c.get("/api" + missed).json()["items"]
    assert [i["id"] for i in items] == [first["id"]]


def test_home_drop_zone_starts_a_course(signed_in):
    c = signed_in
    page = html.unescape(c.get("/").text)
    assert "Drop study material here" in page and 'name="course_id"' in page and 'action="/new"' in page
    r = c.post("/new", data={"course_name": "Histology"}, files={"files": ("epithelium.txt", b"Simple squamous epithelium lines the alveoli. " * 30)},
               follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/courses/")
    assert "Histology" in html.unescape(c.get(r.headers["location"]).text)


def test_build_a_test_from_a_course_is_focused_on_it(signed_in):
    page = html.unescape(signed_in.get("/tests?course=1").text)
    assert "Test Sample: Gluteal region" in page and "Quick tests" not in page
    assert "Quick tests" in html.unescape(signed_in.get("/tests").text)


def test_both_looks_are_served(signed_in):
    """The notebook look is a second stylesheet switched by a cookie; the lab look is the default."""
    page = signed_in.get("/").text
    assert "/static/css/paper.css" in page and "/static/js/look.js" in page
    assert 'data-look="paper"' in page
    assert '<html lang="en">' in page
    signed_in.cookies.set("look", "paper")
    assert '<html lang="en" class="paper">' in signed_in.get("/").text
    assert signed_in.get("/static/css/paper.css").status_code == 200


def test_old_flashcards_are_cleared_on_upgrade(signed_in, tmp_path):
    """Databases from before the app went questions-only lose their flashcards, and only those."""
    from sqlalchemy import text

    from app.models import make_engine, upgrade

    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    with engine.begin() as conn:
        before = conn.execute(text("SELECT COUNT(*) FROM items")).scalar()
        course, source = conn.execute(text("SELECT course_id, source_id FROM items LIMIT 1")).one()
        conn.execute(text(
            "INSERT INTO items (course_id, source_id, kind, topic, payload, state, reps, lapses, suspended, created_at) "
            "VALUES (:c, :s, 'card', '', '{}', 'new', 0, 0, 0, '2026-01-01')"), {"c": course, "s": source})
    upgrade(engine)
    with engine.begin() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM items")).scalar() == before
        assert conn.execute(text("SELECT COUNT(*) FROM items WHERE kind = 'card'")).scalar() == 0


def test_question_tools_and_notes(signed_in):
    """The question screen carries Notes, Calculator and Lab values; a note is saved per question and stays private."""
    c = signed_in
    page = html.unescape(c.get("/study").text)
    assert 'data-panel="notes"' in page and 'data-panel="calc"' in page and 'data-panel="labs"' in page
    assert "136–146 mEq/L" in page and "/static/js/tools.js" in page
    item = c.get("/api/queue").json()["items"][0]
    assert item["note"] == ""
    assert c.put(f"/api/items/{item['id']}/note", json={"note": "  IGN = gluteus maximus  "}).json()["note"] == "IGN = gluteus maximus"
    assert c.get("/api/queue").json()["items"][0]["note"] == "IGN = gluteus maximus"
    assert "Your note" in html.unescape(c.get("/courses/1?tab=questions").text)
    url = c.post("/tests", data={"quick": "mixed"}, follow_redirects=False).headers["location"]
    assert 'data-panel="labs"' in c.get(url).text
    assert any(i["note"] for i in c.get("/api" + url).json()["items"])
    assert c.put(f"/api/items/{item['id']}/note", json={"note": " "}).json()["note"] == ""
    assert c.put("/api/items/99999/note", json={"note": "x"}).status_code == 404


def test_explanation_figures(signed_in):
    """A figure is data on the question: stored if drawable, shown with the explanation."""
    from app.generate import Figure, FigureStep, figure_payload

    flow = Figure(title="Path", kind="flow", steps=[FigureStep(label="A", detail=""), FigureStep(label="B", detail="then")],
                  columns=[], rows=[], highlight=1)
    assert figure_payload(flow)["steps"][1] == {"label": "B", "detail": "then"}
    ragged = Figure(title="T", kind="table", steps=[], columns=["x", "y"], rows=[["1", "2"], ["only one"]], highlight=-1)
    assert figure_payload(ragged) is None  # one usable row is not a comparison
    assert figure_payload(None) is None

    queue = signed_in.get("/api/queue?course=1").json()["items"]  # the sample course
    assert any(i["payload"].get("figure", {}).get("kind") == "flow" for i in queue)
    assert "fig-flow" in signed_in.get("/static/js/figure.js").text
