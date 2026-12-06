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


def test_paste_makes_cards_questions_and_outline(signed_in):
    client = signed_in
    cid = new_course(client)
    r = client.post(f"/courses/{cid}/sources", data={"title": "Gluteal nerves", "text": NOTES}, follow_redirects=False)
    assert r.status_code == 303
    status = client.get(f"/api/courses/{cid}/status").json()["sources"]
    assert [s["status"] for s in status] == ["ready"]
    page = client.get(f"/courses/{cid}")
    assert "4 cards · 1 question" in page.text
    outline = client.get(f"/courses/{cid}?tab=outline").text
    assert "A test summary." in outline and "Point <strong>two</strong>" in outline
    assert "Front 0" in client.get(f"/courses/{cid}?tab=cards").text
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
    assert len(queue) == 5
    assert [i["kind"] for i in queue] == ["card", "card", "card", "question", "card"]
    assert set(queue[0]["preview"]) == {"1", "2", "3", "4"}

    card = queue[0]
    r = client.post(f"/api/items/{card['id']}/review", json={"rating": 4}).json()
    assert r["requeue"] is False and r["next"].endswith(("day", "days"))
    r = client.post(f"/api/items/{queue[1]['id']}/review", json={"rating": 3}).json()
    assert r["requeue"] is True

    question = queue[3]
    assert client.post(f"/api/items/{question['id']}/review", json={"rating": 3}).status_code == 422
    wrong = client.post(f"/api/items/{question['id']}/review", json={"choice": 0}).json()
    assert wrong["correct"] is False and wrong["rating"] == 1 and wrong["requeue"] is True
    right = client.post(f"/api/items/{question['id']}/review", json={"choice": 2, "unsure": True}).json()
    assert right["correct"] is True and right["rating"] == 2

    # The card rated Easy is no longer in today's queue.
    ids = [i["id"] for i in client.get(f"/api/queue?course={cid}").json()["items"]]
    assert card["id"] not in ids
    home = client.get("/").text
    assert "3 of 4 answers" in home  # one wrong question out of four reviews


def test_practice_does_not_reschedule(signed_in):
    client = signed_in
    cid = new_course(client)
    client.post(f"/courses/{cid}/sources", data={"text": NOTES})
    items = client.get(f"/api/queue?course={cid}&mode=practice").json()["items"]
    assert [i["kind"] for i in items] == ["question"]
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
        client.post(f"/api/items/{item['id']}/review", json={"rating": 4})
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
