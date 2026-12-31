#!/usr/bin/env python3
"""Verify the Activities API (activities/): a student starts a try, finishes it once and reads their own results for a
lesson, nobody reaches another student's try, bad data is a 400 and never a 500, a request that is sent twice makes one
try, and the tries survive an export and import into a rebuilt database.

Runs against a throwaway SQLite DB, and checksums the real dev DB before and after to prove it was never touched.

Usage:  python scripts/verify/verify_activities.py        (from the flask repo root)
Exit:   0 all checks passed, 1 otherwise.
"""
import hashlib, os, secrets, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
os.chdir(REPO)
sys.path.insert(0, REPO)
os.environ.setdefault("SECRET_KEY", "verify-activities")

REAL_DB = os.path.join(REPO, "instance", "volumes", "user_management.db")
PASSWORD = "Aa1!" + secrets.token_urlsafe(16)
SESSIONS, RESULTS = "/api/activities/sessions", "/api/activities/results"
LESSON = "/csp/unit-4/build-a-pc"
LEVEL = "build_computer.identify_components"
EVIDENCE = {"score": 90, "duration_s": 340, "mistakes": 1, "hints": 2, "played_at": "2026-12-30T18:00:00Z"}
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


def new_try(**changes):
    return {"provider": "vr", "lesson_id": LESSON, "activity_id": LEVEL, "client_id": secrets.token_hex(16),
            "device": "desktop", **changes}


def main():
    real_before = sha256(REAL_DB) if os.path.exists(REAL_DB) else None
    tmp = tempfile.mkdtemp(prefix="activities-")

    import __init__ as pkg
    from sqlalchemy import create_engine
    app, db = pkg.app, pkg.db

    def use_db(name):
        with app.app_context():
            db.session.remove()
            db.engines[None] = create_engine(f"sqlite:///{os.path.join(tmp, name)}")

    use_db("source.db")
    import main  # noqa: F401  registers every model and blueprint
    from activities.models import ActivitySession
    from model.user import User

    app.config["TESTING"] = True
    app.config["PROPAGATE_EXCEPTIONS"] = False

    def add_users():
        with app.app_context():
            db.create_all()
            for uid, role in (("zz_ada", "User"), ("zz_ben", "User"), ("zz_guest", "Guest"), ("zz_admin", "Admin")):
                User(name=f"Name {uid}", uid=uid, password=PASSWORD, role=role).create().activate()

    def client(uid):
        c = app.test_client()
        r = c.post("/login", data={"username": uid, "password": PASSWORD})
        assert r.status_code in (200, 302), (uid, r.status_code)
        return c

    def results(c, lesson=LESSON):
        r = c.get(RESULTS, query_string={"lesson_id": lesson})
        assert r.status_code == 200, r.data
        return r.get_json()["activities"]

    add_users()
    ada, ben, anyone = client("zz_ada"), client("zz_ben"), app.test_client()

    # A try, from the start to the results
    check("nothing played yet is an empty list", results(ada) == [])
    body = new_try()
    r = ada.post(SESSIONS, json=body)
    first = r.get_json()
    check("a try starts with 201 and isn't finished", r.status_code == 201 and first["completed"] is False, r.data)
    check("a try that isn't finished is not in the results", results(ada) == [])
    r = ada.post(SESSIONS, json=body)
    check("the same client_id again is 200 and the same try",
          r.status_code == 200 and r.get_json()["session_id"] == first["session_id"], r.data)
    done = f"{SESSIONS}/{first['session_id']}/complete"
    r = ada.post(done, json=EVIDENCE)
    check("finishing saves the evidence", r.status_code == 200 and r.get_json()["completed"] is True
          and {k: r.get_json()[k] for k in ("score", "duration_s", "mistakes", "hints")}
          == {k: EVIDENCE[k] for k in ("score", "duration_s", "mistakes", "hints")}, r.data)
    saved = r.get_json()
    r = ada.post(done, json={**EVIDENCE, "score": 100})
    check("finishing again returns the saved result and changes nothing", r.status_code == 200 and r.get_json() == saved, r.data)
    check("the lesson reads the result", results(ada) == [{
        "activity_id": LEVEL, "finished": True, "first_completed_at": "2026-12-30T18:00:00.000Z", "best_score": 90,
        "tries": 1, "duration_s": 340, "mistakes": 1, "hints": 2}], results(ada))
    check("a slash at the end of the permalink finds the same lesson", results(ada, LESSON + "/") == results(ada))
    check("another lesson has its own results", results(ada, "/csp/unit-4/networks") == [])

    # The best try
    for score, seconds in ((95, 500), (95, 200), (40, 10)):
        again = ada.post(SESSIONS, json=new_try()).get_json()["session_id"]
        ada.post(f"{SESSIONS}/{again}/complete", json={**EVIDENCE, "score": score, "duration_s": seconds, "played_at": None})
    line = results(ada)[0]
    check("the numbers are from the best try, and the first finish stays",
          (line["best_score"], line["duration_s"], line["tries"], line["first_completed_at"])
          == (95, 200, 4, "2026-12-30T18:00:00.000Z"), line)

    # Only your own
    check("another student's results don't show Ada's", results(ben) == [])
    r = ben.get(RESULTS, query_string={"lesson_id": LESSON, "uid": "zz_ada"})
    check("asking for another uid still gives your own", r.get_json()["uid"] == "zz_ben" and r.get_json()["activities"] == [])
    open_try = ada.post(SESSIONS, json=body | {"client_id": "open-try"}).get_json()["session_id"]
    r = ben.post(f"{SESSIONS}/{open_try}/complete", json=EVIDENCE)
    missing = ben.post(f"{SESSIONS}/999999/complete", json=EVIDENCE)
    check("another student can't finish Ada's try, and can't tell that it exists",
          r.status_code == missing.status_code == 404 and r.get_json() == missing.get_json(), r.data)
    with app.app_context():
        check("and it stays open", db.session.get(ActivitySession, open_try).completed_at is None)
    r = ben.post(SESSIONS, json=body)
    check("the same client_id from another student is their own try",
          r.status_code == 201 and r.get_json()["session_id"] != first["session_id"], r.data)
    for method, path in (("post", SESSIONS), ("post", done), ("get", RESULTS + "?lesson_id=" + LESSON)):
        check(f"no account is refused with 401: {method} {path[:40]}", getattr(anyone, method)(path).status_code == 401)
    check("a guest account is refused with 403", client("zz_guest").post(SESSIONS, json=new_try()).status_code == 403)
    token = app.test_client()
    signed = token.post("/api/authenticate", json={"uid": "zz_ben", "password": PASSWORD}).headers.get("Set-Cookie", "")
    bearer = {"Authorization": "Bearer " + signed.split(";")[0].split("=", 1)[-1]}
    r = app.test_client().post(SESSIONS, json=new_try(), headers=bearer)
    check("a game signs in with the token in the Authorization header", r.status_code == 201, r.data)

    r = ada.post(f"{SESSIONS}/{2 ** 63}/complete", json=EVIDENCE)
    check("an id larger than any row is a 404", r.status_code == 404, r.data)

    # Bad data
    starts = [{"provider": "nope"}, {"provider": ["vr"]}, {"lesson_id": None}, {"lesson_id": "csp/unit-4"}, {"lesson_id": "/"},
              {"lesson_id": "/" + "x" * 255}, {"activity_id": ""}, {"activity_id": 5}, {"activity_id": "x" * 121},
              {"client_id": None}, {"client_id": "x" * 65}, {"client_id": "\u2603"}, {"device": {"a": 1}}]
    answers = [ada.post(SESSIONS, json=new_try(**bad)).status_code for bad in starts]
    check("bad data in a start is a 400", set(answers) == {400}, list(zip(starts, answers)))
    ends = [{"score": 101}, {"score": -1}, {"score": "90"}, {"score": True}, {"score": 90.5}, {"score": None},
            {"score": float("nan")}, {"duration_s": 10 ** 12}, {"mistakes": -1}, {"hints": []}, {"played_at": "yesterday"},
            {"played_at": 5}, {"played_at": "2026-12-30T18:00:00"}, {"played_at": "0001-01-01T00:00:00+23:00"}]
    answers = [ada.post(f"{SESSIONS}/{open_try}/complete", json={**EVIDENCE, **bad}).status_code for bad in ends]
    check("bad data in a finish is a 400", set(answers) == {400}, list(zip(ends, answers)))
    r = [ada.post(SESSIONS, data="[]", content_type="application/json"), ada.post(SESSIONS), ada.get(RESULTS)]
    check("a body that isn't an object, or no lesson_id, is a 400 with a message",
          all(x.status_code == 400 and x.get_json()["message"] for x in r), [x.status_code for x in r])
    r = ada.post(SESSIONS, json=body | {"activity_id": "build_computer.assemble_system"})
    check("a client_id can't move to another activity", r.status_code == 400, r.data)
    r = ada.post(f"{SESSIONS}/{open_try}/complete", json={**EVIDENCE, "score": 90.0, "played_at": "2999-01-01T00:00:00Z"})
    check("90.0 counts as 90, and a time in the future becomes now",
          r.status_code == 200 and r.get_json()["score"] == 90 and r.get_json()["completed_at"] < "2999", r.data)

    # The same requests at the same moment
    twin = new_try()
    with ThreadPoolExecutor(8) as pool:
        made = list(pool.map(lambda _: app.test_client().post(SESSIONS, json=twin, headers=bearer), range(8)))
        ids = {x.get_json().get("session_id") for x in made}
        check("eight starts at once make one try", len(ids) == 1 and sorted(x.status_code for x in made) == [200] * 7 + [201],
              [x.status_code for x in made])
        path = f"{SESSIONS}/{ids.pop()}/complete"
        ends = list(pool.map(lambda n: app.test_client().post(path, json={**EVIDENCE, "score": n}, headers=bearer), range(8)))
    check("eight finishes at once save one result", len({x.get_json().get("score") for x in ends}) == 1,
          [x.get_json() for x in ends])

    # Backup and restore, into a rebuilt database
    admin = client("zz_admin")
    check("only an Admin exports the tries", ada.get("/api/export/activity_sessions").status_code == 403
          and ada.post("/api/export/import/activity_sessions", json={}).status_code == 403)
    bundle = admin.get("/api/export/activity_sessions").get_json()
    counts, before = admin.get("/api/export/counts").get_json(), results(ada)
    use_db("rebuilt.db")
    add_users()
    admin, ada = client("zz_admin"), client("zz_ada")
    for expected in ("imported", "skipped"):
        r = admin.post("/api/export/import/activity_sessions", json=bundle).get_json()["activity_sessions"]
        check(f"every try is {expected}", r[expected] == len(bundle["activity_sessions"]) and not r["failed"], r)
    check("the results are the same after a rebuild", results(ada) == before, results(ada))
    check("and so is a second export", admin.get("/api/export/activity_sessions").get_json() == bundle)
    check("the migration's count matches", admin.get("/api/export/counts").get_json()["counts"]["activity_sessions"]
          == counts["counts"]["activity_sessions"] == len(bundle["activity_sessions"]))

    # A student who leaves
    from scripts.remove_user import remove_users
    with app.app_context():
        remove_users(["zz_ada"], apply=True, out=lambda line: None)
        check("removing a student removes their tries", User.query.filter_by(_uid="zz_ada").first() is None
              and {x["uid"] for x in admin.get("/api/export/activity_sessions").get_json()["activity_sessions"]} == {"zz_ben"})

    real_after = sha256(REAL_DB) if os.path.exists(REAL_DB) else None
    check("the real dev database was not touched", real_before == real_after)
    print(f"\n{len(_failures)} failed" if _failures else "\nall checks passed")
    sys.exit(1 if _failures else 0)


if __name__ == "__main__":
    main()
