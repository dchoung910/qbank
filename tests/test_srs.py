from datetime import datetime, timedelta, timezone

from app import srs
from app.models import Item


def make_item():
    return Item(kind="question", topic="", payload={"stem": "s", "choices": [], "answer": 0}, state="new", reps=0, lapses=0)


NOW = datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc)


def test_new_question_good_comes_back_in_the_same_sitting():
    item = make_item()
    until = srs.apply_review(item, srs.GOOD, NOW)
    assert item.state == "learning"
    assert until <= srs.SAME_SESSION
    assert item.introduced_at == NOW and item.reps == 1


def test_question_graduates_and_intervals_grow():
    item = make_item()
    now = NOW
    srs.apply_review(item, srs.GOOD, now)
    now = item.due
    first = srs.apply_review(item, srs.GOOD, now)
    assert item.state == "review"
    assert first >= timedelta(days=1)
    now = item.due
    second = srs.apply_review(item, srs.GOOD, now)
    assert second > first


def test_easy_skips_learning():
    item = make_item()
    until = srs.apply_review(item, srs.EASY, NOW)
    assert item.state == "review" and until >= timedelta(days=1)


def test_forgetting_a_review_question_is_a_lapse():
    item = make_item()
    srs.apply_review(item, srs.EASY, NOW)
    until = srs.apply_review(item, srs.AGAIN, item.due)
    assert item.lapses == 1
    assert item.state == "learning"
    assert until <= srs.SAME_SESSION


def test_preview_is_ordered_and_does_not_change_the_item():
    item = make_item()
    labels = srs.preview(item, NOW)
    assert set(labels) == {1, 2, 3, 4}
    assert item.fsrs is None and item.state == "new"
    assert labels[4].endswith(("day", "days"))


def test_state_survives_json_round_trip():
    import json

    item = make_item()
    srs.apply_review(item, srs.GOOD, NOW)
    item.fsrs = json.loads(json.dumps(item.fsrs))
    srs.apply_review(item, srs.GOOD, NOW + timedelta(minutes=10))
    assert item.state == "review"


def test_humanize():
    assert srs.humanize(timedelta(seconds=20)) == "<1 min"
    assert srs.humanize(timedelta(minutes=10)) == "10 min"
    assert srs.humanize(timedelta(hours=5)) == "5 hr"
    assert srs.humanize(timedelta(days=1)) == "1 day"
    assert srs.humanize(timedelta(days=12)) == "12 days"
    assert srs.humanize(timedelta(days=61)) == "2 mo"
    assert srs.humanize(timedelta(days=730)) == "2.0 yr"


def test_day_start_uses_the_students_timezone():
    # 03:00 UTC on Dec 2 is still Dec 1 in New York (UTC-5, offset 300).
    now = datetime(2026, 12, 2, 3, 0, tzinfo=timezone.utc)
    assert srs.day_start(now, 300) == datetime(2026, 12, 1, 5, 0, tzinfo=timezone.utc)
    assert srs.day_start(now, 0) == datetime(2026, 12, 2, 0, 0, tzinfo=timezone.utc)
