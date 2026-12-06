import os
import tempfile

# Keep test data and the cookie secret out of the repo's data/ directory.
os.environ["QBANK_DATA_DIR"] = tempfile.mkdtemp(prefix="qbank-test-")
os.environ.setdefault("QBANK_SECRET_KEY", "test-secret")

import pytest
from fastapi.testclient import TestClient

from app.generate import Choice, Flashcard, OutlineSection, Question, StudySet
from app.main import create_app


def fake_generator(title, text, progress):
    progress("Writing study material")
    return StudySet(
        title=title,
        summary="A test summary.",
        outline=[OutlineSection(heading="Section", points=["Point one", "Point **two**"])],
        cards=[Flashcard(front=f"Front {i}", back=f"Back {i}", topic="Topic") for i in range(4)],
        questions=[
            Question(
                stem="A 30-year-old woman presents. Which is best?",
                choices=[Choice(text=f"Option {c}", why=f"Why {c}") for c in "ABCDE"],
                answer_index=2,
                explanation="Because.",
                topic="Topic",
                difficulty="medium",
            )
        ],
    )


@pytest.fixture
def client(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'test.db'}", generator=fake_generator)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def signed_in(client):
    r = client.post(
        "/signup",
        data={"name": "Ada", "email": "ada@example.com", "password": "correct horse"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    return client
