import re

import pytest

from ai_scholar.models import db, User


@pytest.fixture
def reset_user(app):
    with app.app_context():
        user = User(username="resetme", email="reset@example.com")
        user.set_password("OldPassw0rd!")
        db.session.add(user)
        db.session.commit()
    yield
    with app.app_context():
        User.query.filter_by(username="resetme").delete()
        db.session.commit()


def _capture_link(monkeypatch):
    sent = {}
    monkeypatch.setattr("ai_scholar.endpoints.auth.send_email",
                        lambda to, subject, body: sent.update(to=to, body=body) or True)
    return sent


def test_password_reset_flow(client, reset_user, monkeypatch):
    sent = _capture_link(monkeypatch)
    resp = client.post("/auth/forgot", data={"email": "reset@example.com"})
    assert resp.status_code == 302
    link = re.search(r"http://\S+/auth/reset/\S+", sent["body"]).group(0)
    path = link.split("localhost", 1)[1]

    resp = client.post(path, data={"password": "NewPassw0rd!", "password2": "NewPassw0rd!"})
    assert resp.status_code == 302
    ok = client.post("/auth/login", data={"username": "resetme", "password": "NewPassw0rd!"})
    assert ok.status_code == 302

    # Token is single-use: the password hash changed
    client.get("/auth/logout")
    again = client.post(path, data={"password": "Another1234!", "password2": "Another1234!"})
    assert "/auth/forgot" in again.headers["Location"]


def test_forgot_does_not_reveal_unknown_email(client, monkeypatch):
    sent = _capture_link(monkeypatch)
    resp = client.post("/auth/forgot", data={"email": "nobody@example.com"})
    assert resp.status_code == 302 and not sent


def test_reset_rejects_bad_token(client):
    resp = client.get("/auth/reset/garbage")
    assert "/auth/forgot" in resp.headers["Location"]


def test_admin_only_for_listed_users(app, logged_in_client):
    assert logged_in_client.get("/admin").status_code == 403
    app.config["ADMIN_USERNAMES"] = ["tester"]
    try:
        resp = logged_in_client.get("/admin")
        assert resp.status_code == 200
        assert "Usage statistics" in resp.get_data(as_text=True)
    finally:
        app.config["ADMIN_USERNAMES"] = []
