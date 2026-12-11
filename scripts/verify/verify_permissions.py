#!/usr/bin/env python3
"""Verify model/dataconfigs/permissions.json against the app: the check to run whenever a route is added or changed.

  1. The loader refuses unclear data (a request in two lists, an unknown role, a group with no owner).
  2. Every request the app answers is in the file, and the file lists no request the app does not answer.
  3. The file says the same as the guard written on each route, in development and in production. Once the file is
     enforced for every caller it may hold a route tighter than its guard does; it may never be looser.
  4. Every request the file does not list as open refuses a caller with no account, when really called.

A new route with no entry fails 2. A route listed as guarded that answers an anonymous caller fails 4.

Usage:  python scripts/verify/verify_permissions.py        (from the flask repo root; about a minute)
Exit:   0 all checks passed, 1 otherwise.
"""
import copy, json, os, sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
os.chdir(REPO)
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts", "rbac"))
os.environ.setdefault("SECRET_KEY", "verify-permissions")

import rbac_prober as prober
import rbac_reconcile as rec
from model import permissions

# Callers with no account they can use. An account switched off while it still holds a session is not here: the
# session login does not ask, which the comparison of the evidence reports.
NO_USABLE_ACCOUNT = ["anonymous", "invalid_token", "expired_guest"]
MODES = {"development": False, "production": True}
_failures = []


def check(label, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + label + (f"   [{detail}]" if detail and not cond else ""))
    if not cond:
        _failures.append(label)


# ---------------------------------------------------------------- the rules, each usable on its own

def coverage_problems(app_requests, deciding_line, line_names):
    """Requests the app answers that no line of the file covers, and lines of the file that decide no request of the app."""
    problems, decided = [], set()
    for request in sorted(app_requests):
        method, route = request.split(" ", 1)
        line = deciding_line(method, route)
        if line is None:
            problems.append(f"{request} is not covered by permissions.json")
        else:
            decided.add(line)
    return problems + [f"{name} decides no request of the app" for name in sorted(set(line_names) - decided)]


def no_looser(data, code):
    """Whether everyone the file lets through, the guard in the code lets through too."""
    if data == code:
        return True
    if isinstance(data, list):  # some roles: tighter than any login, than no guard, and than a longer list of roles
        return code in ("anyone", "signed_in") or (isinstance(code, list) and set(data) <= set(code))
    return data == "signed_in" and code == "anyone"


def mirror_problems(reconciled, who_may_call, may_be_tighter=False):
    """Routes where the file and the guard in the code say different things, in either mode.

    While some callers are still in shadow mode the two must say the same. Once the file is enforced for everyone
    (may_be_tighter) it may hold a route tighter than its guard, because the check before the route refuses first.
    It may never be looser: the guard would still refuse, and the file would be wrong about the route.
    """
    problems = []
    for record in reconciled:
        for mode, production in MODES.items():
            code, data = rec.who_may_call(record, mode), who_may_call(record["method"], record["rule"], production)
            if code != data and not (may_be_tighter and no_looser(data, code)):
                problems.append(f'{record["method"]} {record["rule"]} in {mode}: the code lets {code} through, the file says {data}')
    return problems


def tighter_in_the_file(reconciled, who_may_call):
    """Requests the file holds tighter than the guard in the code does, in production."""
    held = []
    for record in reconciled:
        code, data = rec.who_may_call(record, "production"), who_may_call(record["method"], record["rule"], True)
        if code != data and no_looser(data, code):
            held.append(f'{record["method"]} {record["rule"]}')
    return held


def anonymous_problems(probes, who_may_call):
    """Calls by a caller with no account that got past a request the file does not list as open."""
    problems = []
    for probe in probes:
        who = who_may_call(probe["method"], probe["rule"], MODES[probe["mode"]])
        if who != "anyone" and rec.observed(probe) != "refused":
            problems.append(f'{probe["method"]} {probe["rule"]} in {probe["mode"]}: answered {probe["caller"]} with {probe["status"]}, and the file says {who}')
    return problems


def main():
    path = os.path.join(REPO, "model", "dataconfigs", "permissions.json")
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    roles = {"Admin", "Teacher", "User", "Mentor", "Guest"}

    # ---- 1. the loader
    def refused(change, words):
        broken = copy.deepcopy(data)
        change(broken)
        try:
            permissions._check(broken, roles)
        except ValueError as error:
            return words in str(error)
        return False

    def example(group):
        """A path of the file with no variable in it, and a method on it, for this group."""
        return next((path, method) for path, methods in data["paths"].items() if "{}" not in path
                    for method, who in methods.items() if who == group)

    try:
        permissions._check(copy.deepcopy(data), roles)
        check("the file as it is passes the loader's checks", True)
    except ValueError as error:
        check("the file as it is passes the loader's checks", False, str(error))
    free, signed_in, staff, admin = data["free"][0], example("signed_in"), example("staff"), example("admin")
    signed_in_request = f"{signed_in[1]} {signed_in[0]}"
    check("a missing key is refused", refused(lambda d: d.pop("session"), "session is missing"))
    check("a key the file does not have is refused, so a misspelt name is not ignored", refused(lambda d: d.update(pubilc=[]), "pubilc is not a key"))
    for bad in ("GET api/id", "FETCH /api/id", "/api/id", 5):
        check(f"an entry that is not 'METHOD /route' is refused: {bad!r}", refused(lambda d: d["free"].append(bad), "must be a list of 'METHOD /route'"))
    check("the same request twice in one list is refused", refused(lambda d: d["free"].append(free), "twice"))
    check("a request in two lists is refused: it would be both open and a device route", refused(lambda d: d["device_key"].append(free), "it can be in only one"))
    check("a request in free and in paths is refused: it would be both open and guarded", refused(lambda d: d["free"].append(signed_in_request), "it can be in only one"))
    def with_a_group(change):
        """The file has no legacy_open group left, so the checks on a group add a made-up one first."""
        def go(d):
            d["legacy_open"].insert(0, {"owner": "fake-test-owner", "requests": ["GET /fake-test/legacy"]})
            change(d)
        return go

    check("a request in legacy_open and in free is refused", refused(with_a_group(lambda d: d["legacy_open"][0]["requests"].append(free)), "it can be in only one"))
    check("a path rule can not open anything: free is where an open request is written", refused(lambda d: d["paths"][signed_in[0]].update({signed_in[1]: "anyone"}), "written in free")
          and refused(lambda d: d["paths"][signed_in[0]].update({signed_in[1]: "free"}), "written in free"))
    check("a path that is said twice under two names for its variable is refused",
          refused(lambda d: d["paths"].update({"/fake-test/area/{id}": {"GET": "signed_in"}, "/fake-test/area/{name}": {"GET": "signed_in"}}), "is said twice"))
    check("a path that is not a path, has no method or a method that does not exist is refused",
          refused(lambda d: d["paths"].update({"fake-test/area": {"GET": "signed_in"}}), "is not a path")
          and refused(lambda d: d["paths"].update({"/fake-test/area": {}}), "needs at least one method")
          and refused(lambda d: d["paths"].update({"/fake-test/area": {"FETCH": "signed_in"}}), "is not a method"))
    check("a group that is not in groups is refused", refused(lambda d: d["paths"][staff[0]].update({staff[1]: "fake_test_group"}), "not in groups"))
    check("a group naming a role that is not in account_types.json is refused", refused(lambda d: d["groups"].update(staff=["Principal"]), "Principal, which is not a role"))
    check("a group with no roles, one that repeats another's roles, one named signed_in, and one no path uses are refused",
          refused(lambda d: d["groups"].update(staff=[]), "needs a list of roles")
          and refused(lambda d: d["groups"].update(fake_test_copy=list(d["groups"]["staff"])), "repeats the roles")
          and refused(lambda d: d["groups"].update(signed_in=["Admin", "Mentor"]), "cannot be a group's name")
          and refused(lambda d: d["groups"].update(fake_test_unused=["Mentor"]), "used by no path"))
    check("groups and paths must be objects", refused(lambda d: d.update(groups=[]), "groups must give") and refused(lambda d: d.update(paths=[]), "paths must give"))
    check("a request open in development must say who may make it in production",
          refused(lambda d: d["open_in_development"].append(free), "open in development")
          and refused(lambda d: d["open_in_development"].append("GET /fake-test/nowhere"), "open in development"))
    check("a legacy_open group needs an owner", refused(with_a_group(lambda d: d["legacy_open"][0].pop("owner")), "needs an owner")
          and refused(with_a_group(lambda d: d["legacy_open"][0].update(owner="  ")), "needs an owner"))
    check("a legacy_open group with no requests is refused", refused(with_a_group(lambda d: d["legacy_open"][0].update(requests=[])), "lists no requests")
          and refused(lambda d: d.update(legacy_open={}), "list of groups"))

    # ---- who may call, as the loader answers it
    method_route = lambda request: request.split(" ", 1)
    check("a free request is open to anyone", permissions.who_may_call(*method_route(free)) == "anyone")
    with_group = copy.deepcopy(data)
    with_group["legacy_open"] = [{"owner": "fake-test-owner", "requests": ["GET /fake-test/legacy"]}]
    check("a legacy_open request is open to anyone too",
          permissions._decide(permissions._lines(with_group, roles), "GET", permissions.shape("/fake-test/legacy")) == "anyone")
    check("a path gives any active account its request", permissions.who_may_call(*method_route(signed_in_request)) == "signed_in")
    check("a session page and a device request are their own kinds", permissions.who_may_call(*method_route(data["session"][0])) == "session"
          and permissions.who_may_call(*method_route(data["device_key"][0])) == "device_key")
    check("a group's request is for the group's roles, sorted",
          permissions.who_may_call(*method_route(f"{staff[1]} {staff[0]}")) == sorted(data["groups"]["staff"])
          and permissions.who_may_call(*method_route(f"{admin[1]} {admin[0]}")) == sorted(data["groups"]["admin"]))
    development_open = data["open_in_development"][0]
    check("a request open in development is open there and guarded in production",
          permissions.who_may_call(*method_route(development_open), production=False) == "anyone"
          and permissions.who_may_call(*method_route(development_open), production=True) != "anyone")
    check("a request that no line matches is nobody's", permissions.who_may_call("GET", "/fake-test/nowhere") is None)
    top = next(path for path in data["paths"] if path.count("/") == 1)
    check("a route under a path takes the path's group, and a path covers whole segments, not letters",
          permissions.who_may_call("GET", top + "/fake-test-new-route") == data["paths"][top].get("GET")
          and permissions.who_may_call("GET", top + "fake-test") is None)
    method, route = method_route(free)
    check("nothing is open by sitting under a path or under a free request", permissions.who_may_call(method, route + "/fake-test-below") != "anyone"
          and permissions.who_may_call("GET", top + "/fake-test-new-route") != "anyone")
    restricted = data["public_restricted"][0]
    check("every public_restricted request is open to anyone and has a rate limit, and nothing else has one",
          all(permissions.who_may_call(*method_route(r)) == "anyone" and permissions.limit_for(*method_route(r)) is not None for r in data["public_restricted"])
          and len(data["rate_limits"]) == len(data["public_restricted"]) and permissions.limit_for(*method_route(free)) is None)
    check("a public_restricted request with no limit is refused: it has not been reviewed for a rate limit",
          refused(lambda d: d["rate_limits"].pop(restricted), "needs an entry in rate_limits"))
    check("a limit for a request that is not public_restricted is refused", refused(lambda d: d["rate_limits"].update({free: {"max": 1, "seconds": 1}}), "not in public_restricted"))
    check("a limit that is not a max and a number of seconds, each a whole number from 1, is refused",
          all(refused(lambda d, bad=bad: d["rate_limits"].update({restricted: bad}), "must be") for bad in
              ({"max": 0, "seconds": 60}, {"max": 5, "seconds": 0}, {"max": "5", "seconds": 60}, {"max": True, "seconds": 60}, {"max": 5}, {"max": 5, "seconds": 60, "burst": 2}, 5)))
    check("rate_limits must be an object, and name its requests as 'METHOD /route'",
          refused(lambda d: d.update(rate_limits=[]), "rate_limits must give") and refused(lambda d: d["rate_limits"].update({"/fake-test/x": {"max": 1, "seconds": 1}}), "is not 'METHOD /route'"))
    check("two names for one variable give one request one limit, not two",
          refused(lambda d: d["rate_limits"].update({"GET /api/ainpc/status/<string:fake_test_name>": {"max": 1, "seconds": 1}}), "a limit twice"))
    import rbac_paths
    check("the tools read a route's segments as the loader does",
          all(rbac_paths.shape(route) == permissions.shape(route) for route in ("/a", "/a/", "/api/user/<string:uid>/verify", "/uploads/<path:filename>", "/x/<int:id>/y/", "/")))

    # ---- the rules of this script, on small cases
    fake_line = lambda method, route: {"/fake-test/a": "free GET /fake-test/a"}.get(route)
    check("coverage: a route no line covers and a line that decides no route are both reported",
          coverage_problems(["GET /fake-test/a", "GET /fake-test/new"], fake_line, {"free GET /fake-test/a", "free GET /fake-test/gone"})
          == ["GET /fake-test/new is not covered by permissions.json", "free GET /fake-test/gone decides no request of the app"]
          and coverage_problems(["GET /fake-test/a"], fake_line, {"free GET /fake-test/a"}) == [])
    one = rec.reconcile([{"method": "GET", "rule": "/a", "decorators": [{"name": "token_required", "args": ""}],
                          "guard": {"kind": "login", "roles": None, "unknown": [], "runtime_roles": None}}], [], [])
    check("mirror: a file that agrees with the guard gives no problem", mirror_problems(one, lambda m, r, production: "signed_in") == [])
    check("mirror: a file that calls a guarded route open is reported, in both modes", len(mirror_problems(one, lambda m, r, production: "anyone")) == 2)
    check("mirror: a file that differs in one mode only is reported for that mode",
          mirror_problems(one, lambda m, r, production: "signed_in" if production else "anyone") == ["GET /a in development: the code lets signed_in through, the file says anyone"])
    roles_route = rec.reconcile([{"method": "GET", "rule": "/a", "decorators": [{"name": "token_required", "args": ""}],
                                  "guard": {"kind": "roles", "roles": None, "unknown": [], "runtime_roles": ["Admin", "Teacher"]}}], [], [])
    open_route = rec.reconcile([{"method": "GET", "rule": "/a", "decorators": [], "guard": {"kind": "none", "roles": None, "unknown": [], "runtime_roles": None}}], [], [])
    says = lambda who: (lambda m, r, production: who)
    check("mirror: while anyone is in shadow mode, a file tighter than the guard is reported", len(mirror_problems(open_route, says("signed_in"))) == 2)
    check("mirror: enforced for everyone, a file tighter than the guard is accepted: an open route held to a login, a login held to a role, a role list made shorter",
          mirror_problems(open_route, says("signed_in"), True) == [] and mirror_problems(open_route, says(["Admin"]), True) == []
          and mirror_problems(one, says(["Admin"]), True) == [] and mirror_problems(roles_route, says(["Admin"]), True) == [])
    check("mirror: a file looser than the guard is reported even then: the guard would still refuse",
          len(mirror_problems(one, says("anyone"), True)) == 2 and len(mirror_problems(roles_route, says("signed_in"), True)) == 2
          and len(mirror_problems(roles_route, says(["Admin", "Mentor"]), True)) == 2 and len(mirror_problems(roles_route, says("anyone"), True)) == 2)
    session_route = rec.reconcile([{"method": "GET", "rule": "/a", "decorators": [{"name": "login_required", "args": ""}],
                                    "guard": {"kind": "login", "roles": None, "unknown": [], "runtime_roles": None}}], [], [])
    check("mirror: a session page and a device route are never said to be something else", len(mirror_problems(session_route, says("signed_in"), True)) == 2
          and len(mirror_problems(session_route, says(["Admin"]), True)) == 2
          and len(mirror_problems(open_route, says("device_key"), True)) == 2 and len(mirror_problems(open_route, says(None), True)) == 2)
    check("the requests the file holds tighter than the code are listed, and one it holds looser is not among them",
          tighter_in_the_file(open_route, says("signed_in")) == ["GET /a"] and tighter_in_the_file(one, says("signed_in")) == [] and tighter_in_the_file(one, says("anyone")) == [])
    probe = lambda status, caller="anonymous", redirect=None: {"method": "GET", "rule": "/a", "mode": "production", "caller": caller, "status": status, "redirect": redirect}
    guarded_in_file = lambda m, r, production: "signed_in"
    check("anonymous: a guarded request that refuses, or sends to the login page, is fine",
          anonymous_problems([probe(401), probe(403, "expired_guest"), probe(302, redirect="/login?next=/a")], guarded_in_file) == [])
    check("anonymous: a guarded request that answers a caller with no account is reported", len(anonymous_problems([probe(200)], guarded_in_file)) == 1
          and len(anonymous_problems([probe(404, "invalid_token")], guarded_in_file)) == 1)
    check("anonymous: an error is not a refusal", len(anonymous_problems([probe(500)], guarded_in_file)) == 1)
    check("anonymous: a request in no list must refuse too", len(anonymous_problems([probe(200)], lambda m, r, production: None)) == 1)
    check("anonymous: an open request may answer anyone", anonymous_problems([probe(200)], lambda m, r, production: "anyone") == [])

    # ---- 2 and 3. this project: every route is listed, and the file says what the guards say
    inventory = rec.project_inventory()
    app_requests = [f'{r["method"]} {r["rule"]}' for r in inventory]
    problems = coverage_problems(app_requests, permissions.deciding_line, permissions.line_names())
    check(f"every one of the app's {len(app_requests)} requests is covered by a line of the file, and every line decides a request", not problems, "; ".join(problems[:8]))
    from model import account_types
    callers = ["anonymous"] + sorted(set(account_types.assignable_roles()) | set(account_types.guest_roles()))
    for_everyone = all(permissions.enforced(caller) for caller in callers)
    reconciled = rec.reconcile(inventory, [], [])
    problems = mirror_problems(reconciled, permissions.who_may_call, may_be_tighter=for_everyone)
    check("the file says the same as the guard on every route, in development and in production"
          + (", or holds the route tighter" if for_everyone else " (it may not be tighter while some callers are in shadow mode)"), not problems, "; ".join(problems[:8]))
    if for_everyone:
        print(f"      {len(tighter_in_the_file(reconciled, permissions.who_may_call))} requests are held tighter by the file than by the guard in the code")

    # ---- 4. really call every route with no account
    probes = prober.probe_project(list(MODES), callers=NO_USABLE_ACCOUNT)
    problems = anonymous_problems(probes, permissions.who_may_call)
    called = {(p["method"], p["rule"]) for p in probes}
    check(f"every request not listed as open refuses a caller with no account: {len(probes)} calls, as {', '.join(NO_USABLE_ACCOUNT)}, in both modes",
          not problems and len(called) >= len(app_requests) - 1 and {p["mode"] for p in probes} == set(MODES), "; ".join(problems[:8]))

    readme = open(os.path.join(REPO, "model", "dataconfigs", "README.md"), encoding="utf-8").read()
    for word in ("permissions.json", "legacy_open", "public_restricted", "rate_limits", "verify_permissions.py"):
        check(f"the README explains {word}", word in readme)

    print(f"\n{len(_failures)} failed" if _failures else "\nall checks passed")
    sys.exit(1 if _failures else 0)


main()
