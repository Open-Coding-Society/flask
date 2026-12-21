#!/usr/bin/env python3
"""Verify DELETE /api/events/ELEMENTARY_LEADERBOARD/<id>: the account that posted a score may delete it, a Teacher
or an Admin may delete any, and any other account is refused with 403 and the score stays.

Runs against a throwaway SQLite DB, and checksums the real dev DB before and after to prove it was never touched.

Usage:  python scripts/verify/verify_leaderboard_delete.py        (from the flask repo root)
Exit:   0 all checks passed, 1 otherwise.
"""
import hashlib, os, secrets, sys, tempfile

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
os.chdir(REPO)
sys.path.insert(0, REPO)
os.environ.setdefault("SECRET_KEY", "verify-leaderboard-delete")

REAL_DB = os.path.join(REPO, "instance", "volumes", "user_management.db")
PASSWORD = "Aa1!" + secrets.token_urlsafe(16)
PATH = "/api/events/ELEMENTARY_LEADERBOARD"
_failures = []


def check(label, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + label + (f"   [{detail}]" if detail and not cond else ""))
    if not cond:
        _failures.append(label)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()


def main():
    real_before = sha256(REAL_DB) if os.path.exists(REAL_DB) else None
    tmp = tempfile.mkdtemp(prefix="leaderboard-delete-")

    import __init__ as pkg
    from sqlalchemy import create_engine
    app, db = pkg.app, pkg.db
    with app.app_context():
        db.engines[None] = create_engine(f"sqlite:///{os.path.join(tmp, 'new.db')}")
    import main  # noqa: F401  registers every model and blueprint
    from model.user import User
    from model.leaderboard import ElementaryLeaderboardEvent

    app.config["TESTING"] = True
    app.config["PROPAGATE_EXCEPTIONS"] = False
    with app.app_context():
        db.create_all()
        for uid, role in (("zz_owner", "User"), ("zz_other", "User"), ("zz_teacher", "Teacher"), ("zz_admin", "Admin")):
            User(name=f"Name {uid}", uid=uid, password=PASSWORD, role=role).create().activate()

    def client(uid):
        c = app.test_client()
        r = c.post("/login", data={"username": uid, "password": PASSWORD})
        assert r.status_code in (200, 302), (uid, r.status_code)
        return c

    def post_score(c):
        r = c.post(PATH, json={"payload": {"user": "someone", "score": 10, "gameName": "verify"}})
        assert r.status_code == 200, r.data
        return r.get_json()["id"]

    def exists(event_id):
        with app.app_context():
            return ElementaryLeaderboardEvent.query.get(event_id) is not None

    owner, other = client("zz_owner"), client("zz_other")
    score = post_score(owner)
    r = other.delete(f"{PATH}/{score}")
    check("another student cannot delete someone's score (403)", r.status_code == 403, f"{r.status_code} {r.data[:80]}")
    check("and the score stays", exists(score))
    r = owner.delete(f"{PATH}/{score}")
    check("the student who posted it can delete it", r.status_code == 200 and not exists(score), f"{r.status_code}")
    for uid in ("zz_teacher", "zz_admin"):
        score = post_score(owner)
        r = client(uid).delete(f"{PATH}/{score}")
        check(f"{uid} can delete anyone's score", r.status_code == 200 and not exists(score), f"{r.status_code}")
    r = app.test_client().delete(f"{PATH}/{post_score(owner)}")
    check("a caller with no account is refused with 401", r.status_code == 401, f"{r.status_code}")

    real_after = sha256(REAL_DB) if os.path.exists(REAL_DB) else None
    check("the real dev database was not touched", real_before == real_after)
    print(f"\n{len(_failures)} failed" if _failures else "\nall checks passed")
    sys.exit(1 if _failures else 0)


main()
