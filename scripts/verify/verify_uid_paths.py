#!/usr/bin/env python3
"""Verify that a uid cannot point outside the account's own upload folder or change the GitHub address it is
checked against: sign-up, guest sign-up and PUT /api/user refuse a uid with / \\ ? # % or a control character, or
"." / "..", with a 400; a profile picture is written only inside UPLOAD_FOLDER/<uid>; a uid change moves the
upload folder only between folders directly inside UPLOAD_FOLDER; and the GitHub check quotes the uid.
An ordinary uid change still works and still moves the folder.

Runs against a throwaway SQLite DB and a throwaway upload folder, and checksums the real dev DB before and after.

Usage:  python scripts/verify/verify_uid_paths.py        (from the flask repo root)
Exit:   0 all checks passed, 1 otherwise.
"""
import base64, hashlib, os, secrets, sys, tempfile

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
os.chdir(REPO)
sys.path.insert(0, REPO)
os.environ.setdefault("SECRET_KEY", "verify-uid-paths")

REAL_DB = os.path.join(REPO, "instance", "volumes", "user_management.db")
PASSWORD = "Aa1!" + secrets.token_urlsafe(16)
PNG = base64.b64encode(b"not really a png").decode()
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


def files_under(top):
    return sorted(os.path.relpath(os.path.join(d, f), top) for d, _, fs in os.walk(top) for f in fs)


def main():
    real_before = sha256(REAL_DB) if os.path.exists(REAL_DB) else None
    tmp = tempfile.mkdtemp(prefix="uid-paths-")
    sandbox = os.path.join(tmp, "instance")
    uploads = os.path.join(sandbox, "uploads")
    os.makedirs(uploads)

    import __init__ as pkg
    from sqlalchemy import create_engine
    app, db = pkg.app, pkg.db
    with app.app_context():
        db.engines[None] = create_engine(f"sqlite:///{os.path.join(tmp, 'new.db')}")
    import main  # noqa: F401  registers every model and blueprint
    from model.user import User
    from model.pfp import pfp_base64_upload
    from model import github

    app.config.update(TESTING=True, PROPAGATE_EXCEPTIONS=False, UPLOAD_FOLDER=uploads, GITHUB_TOKEN=None)
    with app.app_context():
        db.create_all()
        User(name="Student", uid="zz_student", password=PASSWORD, role="User").create().activate()

    bad = ["a/b", "x/../../escape", "..", ".", "back\\slash", "q?/../x", "h#/x", "pct%2fx", "nl\nx"]

    with app.test_client() as c:
        for uid in bad:
            r = c.post("/api/user/guest", json={"uid": uid, "password": PASSWORD})
            check(f"guest sign-up refuses uid {uid!r} with 400", r.status_code == 400, f"{r.status_code} {r.data[:80]}")
            r = c.post("/api/user", json={"name": "Some Name", "uid": uid, "password": PASSWORD, "accountType": "student"})
            check(f"sign-up refuses uid {uid!r} with 400", r.status_code == 400, f"{r.status_code} {r.data[:80]}")

    with app.test_client() as c:
        r = c.post("/login", data={"username": "zz_student", "password": PASSWORD})
        check("the student logs in", r.status_code in (200, 302))
        for uid in bad:
            r = c.put("/api/user", json={"uid": uid})
            check(f"PUT /api/user refuses uid {uid!r} with 400", r.status_code == 400, f"{r.status_code} {r.data[:80]}")
        with app.app_context():
            check("and the uid is unchanged", User.query.filter_by(_uid="zz_student").first() is not None)

        r = c.put("/api/id/pfp", json={"pfp": PNG})
        check("a profile picture uploads", r.status_code == 200, f"{r.status_code} {r.data[:80]}")
        check("into UPLOAD_FOLDER/<uid>", files_under(uploads) == ["zz_student/zz_student.png"], str(files_under(uploads)))

        r = c.put("/api/user", json={"uid": "zz_renamed"})
        check("an ordinary uid change still works", r.status_code == 200 and r.get_json().get("uid") == "zz_renamed", f"{r.status_code}")
        check("and moves the upload folder with it", os.path.isdir(os.path.join(uploads, "zz_renamed")) and not os.path.exists(os.path.join(uploads, "zz_student")))

    before = files_under(sandbox)
    with app.app_context():
        check("pfp_base64_upload refuses a uid that leaves UPLOAD_FOLDER", pfp_base64_upload(PNG, "../outside") is None)
        check("and writes nothing", files_under(sandbox) == before, str(files_under(sandbox)))

        # An account saved before this rule may still hold such a uid: renaming it must not move a folder outside
        os.makedirs(os.path.join(sandbox, "data", "keep"))
        legacy = User(name="Legacy", uid="zz_legacy", password=PASSWORD).create()
        legacy._uid = "../data"
        db.session.commit()
        legacy.set_uid("zz_legacy2")
        check("a legacy uid's rename does not move a folder from outside UPLOAD_FOLDER",
              os.path.isdir(os.path.join(sandbox, "data", "keep")) and not os.path.exists(os.path.join(uploads, "zz_legacy2")))

    seen = []

    class Answer:
        status_code = 404

    real_get = github.requests.get
    github.requests.get = lambda url, **kw: (seen.append(url), Answer())[1]
    app.config["GITHUB_TOKEN"] = "dummy"
    try:
        with app.app_context():
            github.GitHubUser().get("octocat?/../x")
    finally:
        github.requests.get = real_get
        app.config["GITHUB_TOKEN"] = None
    check("the GitHub check quotes the uid in the URL",
          seen == ["https://api.github.com/users/octocat%3F%2F..%2Fx"], str(seen))

    real_after = sha256(REAL_DB) if os.path.exists(REAL_DB) else None
    check("the real dev database was not touched", real_before == real_after)
    print(f"\n{len(_failures)} failed" if _failures else "\nall checks passed")
    sys.exit(1 if _failures else 0)


main()
