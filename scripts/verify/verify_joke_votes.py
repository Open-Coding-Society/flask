#!/usr/bin/env python3
"""Check public joke reads and signed-in votes using only a temporary database and jokes file."""
import os
import secrets
import sys
import tempfile
from unittest.mock import patch

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
os.chdir(REPO)
sys.path.insert(0, REPO)
os.environ["SECRET_KEY"] = secrets.token_urlsafe(32)
PASSWORD = "Aa1!" + secrets.token_urlsafe(16)


def check(label, condition):
    if not condition:
        raise AssertionError(label)
    print("PASS ", label)


def check_votes(app, host, origin):
    # Flask's test client keeps the login cookie for the given host. It never contacts that host.
    client = app.test_client()
    options = {"base_url": host, "headers": {"Origin": origin, "X-Origin": "client"}}
    for path in ("/api/jokes", "/api/jokes/count", "/api/jokes/random", "/api/jokes/0"):
        check(f"{origin}: GET {path} is public", client.get(path, **options).status_code == 200)
    joke = client.get("/api/jokes/0", **options).get_json()
    votes = (("/api/jokes/like/0", "haha"), ("/api/jokes/jeer/0", "boohoo"))
    for path, _ in votes:
        preflight = client.options(path, base_url=host, headers={
            "Origin": origin, "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "content-type,x-origin",
        })
        allowed = preflight.headers.get("Access-Control-Allow-Headers", "").lower()
        check(f"{path}: credentialed PUT preflight needs no login",
              preflight.status_code in (200, 204) and preflight.headers.get("Access-Control-Allow-Origin") == origin
              and preflight.headers.get("Access-Control-Allow-Credentials") == "true"
              and "content-type" in allowed and "x-origin" in allowed
              and "PUT" in preflight.headers.get("Access-Control-Allow-Methods", ""))
        for suffix in ("", "/"):
            response = client.put(path + suffix, **options)
            check(f"{path}{suffix}: signed out gets 401", response.status_code == 401)

    for uid, expected in (("zz_pending", 403), ("zz_guest", 403), ("zz_voter", 200)):
        client = app.test_client()
        login = client.post("/api/authenticate", json={"uid": uid, "password": PASSWORD}, **options)
        check(f"{uid}: login succeeded", login.status_code == 200)
        for path, field in votes:
            response = client.put(path, **options)
            check(f"{path}: {uid} can read the {expected} response",
                  response.status_code == expected and response.is_json
                  and response.headers.get("Access-Control-Allow-Origin") == origin
                  and response.headers.get("Access-Control-Allow-Credentials") == "true")
            if expected == 200:
                joke[field] += 1
                check(f"{path}: returns the updated joke", response.get_json() == joke)
        check("Only authorized votes change the file", client.get("/api/jokes/0", **options).get_json() == joke)

    session = app.test_client()
    login = session.post("/login", data={"username": "zz_voter", "password": PASSWORD}, **options)
    check("Flask-Login session established", login.status_code == 302)

    # Simulate a readable file without write permission even when the verifier runs as root.
    def read_only(path, mode):
        if mode == "r":
            return open(path, mode)
        raise PermissionError(13, "Permission denied", path)

    with patch("hacks.jokes.open", read_only):
        for path, _ in votes:
            response = session.put(path, **options)
            body = response.get_json()
            check(f"{path}: storage refusal is distinct from an account refusal",
                  response.status_code == 503 and body["code"] == "storage_down" and body["message"]
                  and app.config["DATA_FOLDER"] not in response.get_data(as_text=True)
                  and response.headers.get("Access-Control-Allow-Origin") == origin
                  and response.headers.get("Access-Control-Allow-Credentials") == "true")
        check("Reads still work and neither failed vote changed the file",
              session.get("/api/jokes/0", **options).get_json() == joke)

    for path, field in votes:
        response = session.put(path + "/", **options)
        joke[field] += 1
        check(f"{path}/: a Flask-Login session can vote too", response.status_code == 200 and response.get_json() == joke)


def main():
    from __init__ import app, db
    from sqlalchemy import create_engine

    with tempfile.TemporaryDirectory(prefix="joke-votes-") as folder:
        # main initializes jokes.json as soon as it registers the blueprints.
        app.config.update(TESTING=True, DATA_FOLDER=folder)
        with app.app_context():
            db.engines[None] = create_engine("sqlite://")
        import main  # noqa: F401
        from api import access
        from model.user import User

        with app.app_context():
            db.create_all()
            for uid, role in (("zz_voter", "User"), ("zz_pending", "User"), ("zz_guest", "Guest")):
                db.session.add(User(name=uid, uid=uid, password=PASSWORD, role=role))
            db.session.commit()
            for uid in ("zz_voter", "zz_guest"):
                User.query.filter_by(_uid=uid).first().activate()

        for production, host, origin in (
            (False, "http://localhost:8587", "http://localhost:4500"),
            (True, "https://flask.opencodingsociety.com", "https://pages.opencodingsociety.com"),
        ):
            with patch.dict(os.environ, IS_PRODUCTION=str(production)), patch.object(access, "IS_PRODUCTION", production):
                check_votes(app, host, origin)


if __name__ == "__main__":
    main()
