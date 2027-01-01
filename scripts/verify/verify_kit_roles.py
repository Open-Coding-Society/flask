#!/usr/bin/env python3
"""Verify the kits in model/dataconfigs/account_types.json: the same roles in every kit, with the kit's own names.

A server picks its kit with the KIT setting when it starts, so each kit (and no kit) is tried in its own process:
the real app against a throwaway SQLite database. The real dev DB is checksummed before and after.

Usage:  python scripts/verify/verify_kit_roles.py        (from the flask repo root)
Exit:   0 all checks passed, 1 otherwise.
"""
import copy, hashlib, json, os, secrets, subprocess, sys, tempfile
from unittest.mock import patch

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
os.chdir(REPO)
sys.path.insert(0, REPO)
os.environ.setdefault("SECRET_KEY", "verify-kit-roles")

REAL_DB = os.path.join(REPO, "instance", "volumes", "user_management.db")
# the settings that name the starting accounts: emptied, so a developer's .env does not change what is checked
SEED_SETTINGS = [f"{who}_{what}" for who in ("ADMIN", "TEACHER", "USER", "MENTOR", "MY") for what in ("USER", "NAME", "UID", "PASSWORD", "ROLE", "PFP")]
STUDENT_EMAIL = "someone@stu.powayusd.com"

ROLES = {"admin": "Admin", "staff": "Teacher", "member": "User", "collaborator": "Mentor", "guest": "Guest"}
KITS = {
    "website": {"Admin": "admin", "Owner": "staff", "Guest": "guest"},
    "business": {"Admin": "admin", "Manager": "staff", "User": "member", "Advisor": "collaborator", "Guest": "guest"},
    "education": {"Admin": "admin", "Teacher": "staff", "Student": "member", "Mentor": "collaborator", "Guest": "guest"},
}
# What a server says and does with each KIT. "" is a server that sets none: exactly what it did before there were kits.
EXPECTED = {
    "": {"labels": ["I am a Student", "I am a Mentor", "I am a guest"], "school_and_google": ["student"], "staff": "Teacher", "ask": "Ask a teacher",
         "starting": {"admin": ("Admin", "Admin Name"), "teacher": ("Teacher", "Teacher Name"), "user": ("User", "User Name"), "convenience": ("User", "convenience")}},
    "website": {"labels": ["I am a Guest"], "school_and_google": [], "staff": "Owner", "ask": "Ask an owner",
                "starting": {"admin": ("Admin", "Admin Name"), "owner": ("Teacher", "Owner Name")}},
    "business": {"labels": ["I am a User", "I am an Advisor", "I am a Guest"], "school_and_google": [], "staff": "Manager", "ask": "Ask a manager",
                 "starting": {"admin": ("Admin", "Admin Name"), "manager": ("Teacher", "Manager Name"), "user": ("User", "User Name"),
                              "ada": ("Mentor", "Ada Lovelace")}},
    "education": {"labels": ["I am a Student", "I am a Mentor", "I am a Guest"], "school_and_google": ["student"], "staff": "Teacher", "ask": "Ask a teacher",
                  "starting": {"admin": ("Admin", "Admin Name"), "teacher": ("Teacher", "Teacher Name"), "student": ("User", "Student Name"),
                               "ada": ("Mentor", "Ada Lovelace")}},
}
_failures = []


def check(label, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + label + (f"   [{detail}]" if detail and not cond else ""))
    if not cond:
        _failures.append(label)


def sha256(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def environment(kit, **more):
    return {**os.environ, **{name: "" for name in SEED_SETTINGS}, "KIT": kit, "DEFAULT_PASSWORD": "Aa1!" + secrets.token_urlsafe(16), **more}


class AnyGitHubAccount:
    def get(self, uid):
        return {}, 200


def new_server(folder):
    """The real app on an empty database in folder, and the accounts it starts with."""
    import __init__ as pkg
    from sqlalchemy import create_engine
    with pkg.app.app_context():
        pkg.db.engines[None] = create_engine(f"sqlite:///{os.path.join(folder, 'new.db')}")
    import main  # noqa: F401  registers every model and blueprint
    from model.user import User, initUsers
    initUsers()
    with pkg.app.app_context():
        return pkg.app, {u.uid: u for u in User.query.all()}


def try_kit(kit):
    """Every check of one kit, in the process that was started with KIT set to it."""
    says = lambda label: f"{kit or 'no kit'}: {label}"
    expected = EXPECTED[kit]
    members = kit != "website"  # a Website has no member or collaborator

    folder = tempfile.mkdtemp(prefix="kitroles-")
    app, starting = new_server(folder)
    from model import account_types, guest_window
    from model.persona import initPersonas, initPersonaUsers
    from model.user import User
    app.config["TESTING"] = True
    app.config["GUEST_WINDOW_FILE"] = os.path.join(folder, "guest_window.json")

    def account(uid):
        with app.app_context():
            user = User.query.filter_by(_uid=uid).first()
            return user and (user.role, bool(user.active))

    def sign_up(uid, **body):
        with app.test_client() as c, patch("api.user.GitHubUser", AnyGitHubAccount), \
                patch("api.user.verified_google_email", lambda token, domains: STUDENT_EMAIL if token else None):
            return c.post("/api/user", json={"name": uid, "uid": uid, "password": app.config["DEFAULT_PASSWORD"], "email": f"{uid}@example.com", **body})

    # ---- the starting accounts
    made = {uid: (u.role, u.name) for uid, u in starting.items()}
    check(says("the starting accounts are the kit's"), made == expected["starting"], str(made))
    check(says("every starting account can be used at once"), all(u.active and not u.verification_due for u in starting.values()),
          str({uid: u.verification_state for uid, u in starting.items()}))
    sys.path.insert(0, os.path.join(REPO, "scripts"))
    import db_utils  # what a copy of production leaves out, because initUsers makes it here
    check(says("the database scripts know the same starting accounts"), set(db_utils.DEFAULT_DATA["users"]) == set(made), str(db_utils.DEFAULT_DATA["users"]))
    initPersonas()
    initPersonaUsers()
    with app.app_context():
        examples = User.query.filter(User._uid.notin_(list(made))).count()
    check(says("the example students for personas are made only where there are members"), (examples > 0) == members, str(examples))

    # ---- what the sign-up form is told
    with app.test_client() as c:
        body = c.get("/api/signup-options").get_json()
    types = body["account_types"]
    check(says("the sign-up form offers the kit's names"), [t["label"] for t in types] == expected["labels"], str([t["label"] for t in types]))
    check(says("the form starts on a type it offers"), body["default_account_type"] == types[0]["id"], body["default_account_type"])
    check(says("only a kit for a school asks for a school"), [t["id"] for t in types if t["asks_school"]] == expected["school_and_google"], str(types))
    check(says("only a kit for a school has the Google step"), [t["id"] for t in types if t["google_step"] or t["google_domains"] or t["google_prompt"]] == expected["school_and_google"], str(types))

    # ---- who can sign up, and as what
    r = sign_up("zz_closed", accountType="guest")
    check(says("a guest is told who can open the Guest Window"), r.status_code == 403 and expected["ask"] + " to open the Guest Window." in r.get_json()["message"], r.get_data(as_text=True)[:200])
    with app.app_context():
        guest_window.open_for(30)
    r = sign_up("zz_guest", accountType="guest")
    check(says("a guest signs up while the window is open"), r.status_code == 200 and account("zz_guest") == ("Guest", True), str((r.status_code, account("zz_guest"))))
    check(says("only a kit with Google sign-in resets a member's password with the student check"),
          account_types.resets_by_student_check("User") == bool(expected["school_and_google"]))
    member, mentor = sign_up("zz_member", accountType="student", idToken="from-google"), sign_up("zz_mentor", accountType="mentor")
    if members:
        by_google = bool(expected["school_and_google"])
        check(says("a member is stored as User" + (", active because Google verified the school email" if by_google else ", waiting for approval even with a school Google account")),
              member.status_code == 200 and account("zz_member") == ("User", by_google), str((member.status_code, account("zz_member"))))
        check(says("a collaborator is stored as Mentor, waiting for approval"), mentor.status_code == 200 and account("zz_mentor") == ("Mentor", False), str((mentor.status_code, account("zz_mentor"))))
    else:
        check(says("nobody can sign up as a member or a collaborator, even while guests can"),
              member.status_code == mentor.status_code == 403 and account("zz_member") is None and account("zz_mentor") is None, str((member.status_code, mentor.status_code)))
        with app.test_client() as c:
            r = c.post("/api/user/guest", json={"uid": "zz_old_form", "password": app.config["DEFAULT_PASSWORD"]})
        check(says("nor with the older guest form, which makes a member"), r.status_code == 403 and account("zz_old_form") is None, str((r.status_code, account("zz_old_form"))))
        r = sign_up("zz_unnamed")
        check(says("a sign-up that names no type is a guest"), account("zz_unnamed") == ("Guest", True), str((r.status_code, account("zz_unnamed"))))

    # ---- what staff see and can do
    staff_uid = next(uid for uid, (role, _name) in expected["starting"].items() if role == "Teacher")
    with app.test_client() as c:
        c.post("/login", data={"username": "admin", "password": app.config["DEFAULT_PASSWORD"]})
        page = c.get("/users/table2").get_data(as_text=True)
        check(says("the user table shows the kit's name, and still sends the stored role"),
              f"<td>{expected['staff']}</td>" in page and f'<option value="Teacher">{expected["staff"]}</option>' in page and 'data-role="Teacher"' in page)
        offers = [role for role in ("User", "Mentor") if f'<option value="{role}">' in page.split('id="roleSelect"')[1]]
        check(says("an account can only be given a role the kit has"), offers == (["User", "Mentor"] if members else []), str(offers))
        assert c.post("/api/authenticate", json={"uid": "admin", "password": app.config["DEFAULT_PASSWORD"]}).status_code == 200
        r = c.post(f"/api/user/{staff_uid}/role", json={"role": "Admin"})
        check(says("the last of the staff is kept, and the message uses the kit's name"), r.status_code == 409 and f"active {expected['staff']} account" in r.get_json()["message"], r.get_data(as_text=True)[:200])
        r = c.post("/api/user/zz_guest/role", json={"role": "Mentor"})
        check(says("Flask answers the same as the screen for a role the kit " + ("has" if members else "does not have")),
              (r.status_code, account("zz_guest")[0]) == ((200, "Mentor") if members else (400, "Guest")), f"{r.status_code} {r.get_data(as_text=True)[:120]}")
        r = c.post("/api/user/admin-create", json={"accountType": "mentor", "name": "zz_made", "uid": "zz_made", "password": app.config["DEFAULT_PASSWORD"]})
        check(says("staff can create a collaborator" + ("" if members else " only where the kit has one")),
              (r.status_code, account("zz_made")) == ((200, ("Mentor", False)) if members else (400, None)), f"{r.status_code} {r.get_data(as_text=True)[:120]}")


def main():
    real_before = sha256(REAL_DB) if os.path.exists(REAL_DB) else None
    os.environ["KIT"] = ""  # this process reads the data as a server with no kit does

    # ---- the data is the table: five roles, and what each kit calls them
    with open(os.path.join(REPO, "model", "dataconfigs", "account_types.json"), encoding="utf-8") as fh:
        data = json.load(fh)
    check("role_definitions has the five roles, each with the role stored on accounts", {name: d["role"] for name, d in data.get("role_definitions", {}).items()} == ROLES)
    check("each kit names the roles it has", {name: kit["roles"] for name, kit in data.get("kits", {}).items()} == KITS)

    from model import account_types

    def refused(mutate):
        bad = copy.deepcopy(data)
        try:
            mutate(bad)
            account_types._check(bad)
            return ""
        except ValueError as e:
            return str(e)
    kit = lambda d, name="business": d["kits"][name]
    check("the data as it is passes", refused(lambda d: None) == "", refused(lambda d: None))
    for label, mutate, word in [
        ("a kit role that is not in role_definitions", lambda d: kit(d)["roles"].update(Helper="helper"), "helper"),
        ("two names for one role in a kit", lambda d: kit(d)["roles"].update(Boss="staff"), "staff"),
        ("a blank name", lambda d: kit(d)["roles"].update({" ": kit(d)["roles"].pop("Advisor")}), "business"),
        ("a kit with no name for its staff", lambda d: kit(d)["roles"].pop("Manager"), "Teacher"),
        ("a kit with no roles", lambda d: kit(d).pop("roles"), "business.roles"),
        ("a kit nobody can sign up to", lambda d: kit(d, "website")["roles"].pop("Guest"), "website"),
        ("a setting a kit does not have, such as a typo", lambda d: kit(d).update(google_signin=True), "google_signin"),
        ("google_sign_in or asks_school that is not true or false", lambda d: kit(d).update(asks_school="no"), "asks_school"),
        ("a role definition whose role no account type or staff role has", lambda d: d["role_definitions"]["guest"].update(role="Visitor"), "Visitor"),
        ("a role definition that is missing", lambda d: d["role_definitions"].pop("staff"), "staff"),
        ("data with no role_definitions, even with no kits", lambda d: (d.pop("role_definitions"), d.pop("kits")), "role_definitions"),
    ]:
        message = refused(mutate)
        check(f"startup refuses {label}, and says which", word in message, message or "not refused")

    start = lambda name: subprocess.run([sys.executable, "-c", "from model import account_types as a; print(a.shown_name('Teacher'))"],
                                        cwd=REPO, env=environment(name), capture_output=True, text=True)
    done = start("busness")
    check("startup refuses a KIT that is not one of the kits, and lists them", done.returncode != 0 and "busness" in done.stderr and "website, business, education" in done.stderr, done.stderr[-200:])
    check("KIT is read without minding capitals or spaces", start(" Business ").stdout.strip() == "Manager", start(" Business ").stderr[-200:])

    # ---- the settings of the starting collaborator
    own = "Aa1!" + secrets.token_urlsafe(16)
    for label, name, settings, wanted in [
        ("MENTOR_UID and MENTOR_USER name a kit's collaborator", "business", {"MENTOR_UID": "jane", "MENTOR_USER": "Jane Doe"}, [["jane", "Jane Doe", "default.png"]]),
        ("one named by MENTOR_UID alone is not called Ada", "business", {"MENTOR_UID": "jane"}, [["jane", "Advisor Name", "default.png"]]),
        ("nor is one named by MENTOR_USER alone", "education", {"MENTOR_USER": "Jane Doe"}, [["mentor", "Jane Doe", "default.png"]]),
        ("a server with no kit has a Mentor when MENTOR_UID names one", "", {"MENTOR_UID": "ada"}, [["ada", "Mentor Name", "default.png"]]),
        ("a kit without the role has none, even when MENTOR_UID names one", "website", {"MENTOR_UID": "ada"}, []),
        ("MENTOR_PASSWORD is enough without a DEFAULT_PASSWORD", "education", {"DEFAULT_PASSWORD": "", "MENTOR_PASSWORD": own}, [["ada", "Ada Lovelace", "ada.png"]]),
        ("a kit that sets neither password has none", "business", {"DEFAULT_PASSWORD": ""}, []),
        ("nor in production", "business", {"DEFAULT_PASSWORD": "", "IS_PRODUCTION": "true"}, []),
    ]:
        done = subprocess.run([sys.executable, os.path.abspath(__file__), "--collaborators"], cwd=REPO, env=environment(name, **settings), capture_output=True, text=True)
        answer = done.stdout.splitlines()[-1] if done.returncode == 0 else done.stderr[-600:]
        check(label, answer == json.dumps({"made": wanted, "scripts": [uid for uid, _name, _picture in wanted]}), answer)
        if not wanted and name == "business":
            check("and it says which setting to add", "MENTOR_PASSWORD or DEFAULT_PASSWORD" in done.stdout, done.stdout[-400:])

    check("Ada's picture comes with the repo", os.path.isfile(os.path.join(REPO, "instance", "uploads", "ada", "ada.png")))

    # ---- each kit, and no kit, on its own server
    for name in EXPECTED:
        done = subprocess.run([sys.executable, os.path.abspath(__file__), "--kit", name], cwd=REPO, env=environment(name), capture_output=True, text=True)
        results = [line for line in done.stdout.splitlines() if line.startswith(("PASS  ", "FAIL  "))]
        print("\n".join(results))
        _failures.extend(line for line in results if line.startswith("FAIL  "))
        check(f"{name or 'no kit'}: the server started and every check ran", done.returncode in (0, 1) and "DONE" in done.stdout, done.stderr[-600:])

    check("the real dev database was not touched", real_before == (sha256(REAL_DB) if os.path.exists(REAL_DB) else None))
    print(f"\n{'ALL PASSED' if not _failures else f'{len(_failures)} FAILED'}")
    sys.exit(1 if _failures else 0)


def print_collaborators():
    """The Mentors this server starts with, and the ones scripts/db_utils.py expects, for main() to read."""
    _app, starting = new_server(tempfile.mkdtemp(prefix="kitroles-"))
    sys.path.insert(0, os.path.join(REPO, "scripts"))
    import db_utils
    others = {uid for uid, u in starting.items() if u.role != "Mentor"}
    print(json.dumps({"made": [[uid, u.name, u.pfp] for uid, u in starting.items() if u.role == "Mentor"],
                      "scripts": [uid for uid in db_utils.DEFAULT_DATA["users"] if uid not in others]}))


if __name__ == "__main__":
    if sys.argv[1:] == ["--collaborators"]:
        print_collaborators()
        sys.exit(0)
    if sys.argv[1:2] == ["--kit"]:
        try_kit(sys.argv[2])
        print("DONE")
        sys.exit(1 if _failures else 0)
    main()
