import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest


@pytest.fixture(scope="session")
def app():
    from ai_scholar.app_factory import app_factory
    from ai_scholar.models import db, User

    app = app_factory.create_app("testing")
    with app.app_context():
        user = User(username="tester", email="tester@example.com")
        user.set_password("Passw0rd!")
        db.session.add(user)
        db.session.commit()
    return app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def logged_in_client(client):
    resp = client.post("/auth/login", data={"username": "tester", "password": "Passw0rd!"})
    assert resp.status_code == 302
    return client
