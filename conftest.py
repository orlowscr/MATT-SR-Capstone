import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import create_app  # noqa: E402
from extensions import db  # noqa: E402
from seed import seed_database  # noqa: E402

# Test-only password for the seeded demo accounts. Not used anywhere else.
TEST_PASSWORD = "test-password-123"


@pytest.fixture()
def app():
    # In-memory SQLite: tests never touch Neon and need no network.
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://",
                      "SQLALCHEMY_ENGINE_OPTIONS": {}, "SECRET_KEY": "test"})
    with app.app_context():
        db.create_all()
        seed_database(demo_password=TEST_PASSWORD)
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def anon(app):
    """A client that is not signed in."""
    return app.test_client()


def _client_as(app, username):
    client = app.test_client()
    resp = client.post("/api/login", json={"username": username, "password": TEST_PASSWORD})
    assert resp.status_code == 200, resp.get_json()
    return client


@pytest.fixture()
def login(app):
    """login("assessor_a") -> a test client signed in as that demo account."""
    return lambda username: _client_as(app, username)


@pytest.fixture()
def client(app):
    """Signed in as an assessment lead, who sees every team (used by the older data tests)."""
    return _client_as(app, "lead1")
