"""Who may make each request, read from dataconfigs/permissions.json so a fork of OCS changes data, not code.

A request is written "METHOD route", with the route as Flask knows it: "GET /api/id",
"POST /api/user/<string:uid>/verify". The file is short on purpose. Requests that need an account are given by
"paths": for a path and a method, the group that may make it, which covers every path under it until a deeper path
says something else. Requests that anyone may make, and the two special kinds, are written out one by one, so that a
new route can never become open, or a session page, or a device route, by sitting under a path:

  free                 anyone may make it, with or without an account, and that is on purpose (the home page, login,
                       sign-up)
  public_restricted    open on purpose too, but it runs code or spends a provider's credit, so it has been reviewed
                       to run in a sandbox and under a rate limit. Nothing goes here without that review, and the
                       loader refuses one with no entry in rate_limits.
  rate_limits          for each public_restricted request, the most one visitor (by client address) may make in a
                       number of seconds: {"max": 20, "seconds": 60}. api/rate_limit.py applies it before the route.
  legacy_open          anyone can make it today because it always was so, and nobody has yet decided that it should
                       be. Kept in groups, each with an owner, so the list gets shorter.
  device_key           made by a device that sends the device key; the route checks the key itself
  session              a page behind the Flask session login
  paths                for a path and a method: "signed_in" (any active account) or the name of a group, a set of roles
                       named in "groups". Each method on its own. A variable is written {}.
  groups               names for sets of roles, such as staff = Admin and Teacher. Each role must be one in
                       account_types.json.

  open_in_development  requests that are open while IS_PRODUCTION is not true, and in production are held to the
                       level "paths" gives them

  enforce              the callers this file is enforced for: "anonymous" (no usable login) and role names. A caller
                       in it who is not allowed is refused before the route (api/access.py). For every other
                       caller the file is only compared with what the route does, and a difference is logged.

For a request, the most specific line that matches decides: the longest path, and between two of one length, the one
with a fixed segment where the other has a variable. A request that no line matches is one nobody may make.

This file says who gets as far as the route. A check written inside a route (that an account may change only its own
record, for one) is still made there.
"""
import json
import os
import re

from model import account_types

OPEN_TO_ANYONE = ("free", "public_restricted", "legacy_open")
# lists of single requests; each request is in only one, except open_in_development, which says more about a request
LISTS = ("free", "public_restricted", "open_in_development", "device_key", "session")
KEYS = LISTS + ("legacy_open", "groups", "paths", "enforce", "rate_limits")
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
SIGNED_IN = "signed_in"
ANONYMOUS = "anonymous"
_REQUEST = re.compile(r"(GET|POST|PUT|PATCH|DELETE) /\S*")
_GROUP_NAME = re.compile(r"[a-z][a-z0-9_]*")


def shape(route):
    """A route as its segments, every variable written "{}", so that two names for one variable are one route.

    A "<...>" holds one variable, and a slash inside it does not split it. A trailing slash stays: "/a/" is not "/a".
    """
    parts, current, depth = [], "", 0
    for char in route[1:]:
        if char in "<{":
            depth += 1
        elif char in ">}":
            depth -= 1
        if char == "/" and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += char
    parts.append(current)
    return tuple("{}" if part[:1] in "<{" and part else part for part in parts)


def _requests(value, where):
    if not isinstance(value, list) or not all(isinstance(item, str) and _REQUEST.fullmatch(item) for item in value):
        raise ValueError(f"permissions.json: {where} must be a list of 'METHOD /route' entries")
    if len(set(value)) != len(value):
        repeated = sorted({item for item in value if value.count(item) > 1})[0]
        raise ValueError(f"permissions.json: {where} lists {repeated} twice")
    return value


def _groups(data, known_roles):
    """Each group's name with its sorted roles."""
    groups = data["groups"]
    if not isinstance(groups, dict):
        raise ValueError("permissions.json: groups must give a list of roles for each group name")
    seen = {}
    for name, roles in groups.items():
        if not _GROUP_NAME.fullmatch(name) or name == SIGNED_IN:
            raise ValueError(f"permissions.json: \"{name}\" cannot be a group's name")
        if not isinstance(roles, list) or not roles or not all(isinstance(role, str) for role in roles):
            raise ValueError(f"permissions.json: the group {name} needs a list of roles")
        for role in roles:
            if role not in known_roles:
                raise ValueError(f"permissions.json: the group {name} names {role}, which is not a role in account_types.json")
        if len(set(roles)) != len(roles):
            raise ValueError(f"permissions.json: the group {name} names a role twice")
        key = tuple(sorted(roles))
        if key in seen:
            raise ValueError(f"permissions.json: the group {name} repeats the roles of the group {seen[key]}: use that one")
        seen[key] = name
    return {name: sorted(roles) for name, roles in groups.items()}


def _lines(data, known_roles):
    """Every line of the file that can decide a request: (name, method, shape, covers what is below, who).

    Raises ValueError for data that is unclear about who may make a request, so a typo fails at startup.
    """
    for key in KEYS:
        if key not in data:
            raise ValueError(f"permissions.json: {key} is missing")
    for key in data:
        if key not in KEYS:
            raise ValueError(f"permissions.json: {key} is not a key this file has")
    lines, taken = [], {}

    def place(request, name, covers_below, who):
        method, route = request.split(" ", 1)
        key = (method, shape(route))
        if key in taken:
            raise ValueError(f"permissions.json: {request} is in {taken[key]} and in {name}; it can be in only one")
        taken[key] = name
        lines.append((f"{name} {request}", method, key[1], covers_below, who))

    for name in LISTS:
        for request in _requests(data[name], name):
            if name != "open_in_development":
                place(request, name, False, "anyone" if name in OPEN_TO_ANYONE else name)
    if not isinstance(data["legacy_open"], list):
        raise ValueError("permissions.json: legacy_open must be a list of groups")
    for number, group in enumerate(data["legacy_open"], 1):
        name = f"legacy_open group {number}"
        if not isinstance(group, dict) or not isinstance(group.get("owner"), str) or not group["owner"].strip():
            raise ValueError(f"permissions.json: {name} needs an owner")
        if not group.get("requests"):
            raise ValueError(f"permissions.json: {name} lists no requests")
        for request in _requests(group["requests"], name):
            place(request, "legacy_open", False, "anyone")

    groups = _groups(data, known_roles)
    if not isinstance(data["paths"], dict):
        raise ValueError("permissions.json: paths must give the groups that may make each method of a path")
    used = set()
    for route, methods in data["paths"].items():
        if not isinstance(route, str) or not route.startswith("/") or re.search(r"\s", route):
            raise ValueError(f"permissions.json: paths: \"{route}\" is not a path")
        if not isinstance(methods, dict) or not methods:
            raise ValueError(f"permissions.json: {route} needs at least one method")
        for method, group in methods.items():
            if method not in METHODS:
                raise ValueError(f"permissions.json: {route}: {method} is not a method; the methods are {', '.join(METHODS)}")
            if group != SIGNED_IN and group not in groups:
                raise ValueError(f"permissions.json: {route} names the group {group}, which is not in groups. "
                                 "A request anyone may make is written in free")
            used.add(group)
            key = (method, shape(route))
            if key in taken:
                raise ValueError(f"permissions.json: {method} {route} is in {taken[key]} and in paths; it can be in only one"
                                 if taken[key] != "paths" else f"permissions.json: {method} {route} is said twice")
            taken[key] = "paths"
            lines.append((f"paths {method} {route}", method, key[1], True, SIGNED_IN if group == SIGNED_IN else groups[group]))
    for name in groups:
        if name not in used:
            raise ValueError(f"permissions.json: the group {name} is used by no path")

    _limits(data, taken)
    enforce = data["enforce"]
    if not isinstance(enforce, list) or len(set(map(str, enforce))) != len(enforce):
        raise ValueError("permissions.json: enforce must be a list of callers, each once")
    for caller in enforce:
        if caller != ANONYMOUS and caller not in known_roles:
            raise ValueError(f"permissions.json: enforce names {caller}, which is not \"anonymous\" or a role in account_types.json")
    for request in data["open_in_development"]:
        method, route = request.split(" ", 1)
        who = _decide(lines, method, shape(route), only_paths=True)
        if taken.get((method, shape(route)), "paths") != "paths" or who is None:
            raise ValueError(f"permissions.json: {request} is open in development, so paths must say who may make it in production")
    return lines


def _limits(data, taken):
    """{(method, shape): (max, seconds)} for the public_restricted requests, which must each have one."""
    limits = data["rate_limits"]
    if not isinstance(limits, dict):
        raise ValueError("permissions.json: rate_limits must give the limit of each public_restricted request")
    out = {}
    for request, limit in limits.items():
        if not isinstance(request, str) or not _REQUEST.fullmatch(request):
            raise ValueError(f"permissions.json: rate_limits: \"{request}\" is not 'METHOD /route'")
        method, route = request.split(" ", 1)
        key = (method, shape(route))
        if not taken.get(key, "").startswith("public_restricted"):
            raise ValueError(f"permissions.json: rate_limits names {request}, which is not in public_restricted")
        if (not isinstance(limit, dict) or set(limit) != {"max", "seconds"}
                or any(not isinstance(limit[name], int) or isinstance(limit[name], bool) or limit[name] < 1 for name in limit)):
            raise ValueError(f"permissions.json: the limit of {request} must be {{\"max\": N, \"seconds\": N}}, each a whole number, 1 or more")
        if key in out:
            raise ValueError(f"permissions.json: rate_limits gives {request} a limit twice")
        out[key] = (limit["max"], limit["seconds"])
    for key, name in taken.items():
        if name.startswith("public_restricted") and key not in out:
            raise ValueError(f"permissions.json: {key[0]} /{'/'.join(key[1])} is public_restricted, so it needs an entry in rate_limits")
    return out


def _more_specific(one, other):
    if len(one) != len(other):
        return len(one) > len(other)
    for a, b in zip(one, other):
        if (a != "{}") != (b != "{}"):
            return a != "{}"
    return False


def _matches(line, method, asked):
    _name, line_method, line_shape, covers_below, _who = line
    if line_method != method or len(line_shape) > len(asked) or (not covers_below and len(line_shape) != len(asked)):
        return False
    return all(a == "{}" or a == b for a, b in zip(line_shape, asked))


def _best(lines, method, asked, only_paths=False):
    best = None
    for line in lines:
        if only_paths and not line[3]:
            continue
        if _matches(line, method, asked) and (best is None or _more_specific(line[2], best[2])):
            best = line
    return best


def _decide(lines, method, asked, only_paths=False):
    line = _best(lines, method, asked, only_paths)
    return None if line is None else line[4]


def _check(data, known_roles):
    """Refuse data that is unclear about who may make a request, so a typo fails at startup."""
    _lines(data, known_roles)


def _read():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dataconfigs", "permissions.json")
    with open(path) as fh:
        data = json.load(fh)
    known_roles = set(account_types.assignable_roles()) | set(account_types.guest_roles())
    return data, _lines(data, known_roles)


_data, _all_lines = _read()
_limits_table = _limits(_data, {(method, line_shape): name.split(" ", 1)[0] for name, method, line_shape, _below, _who in _all_lines})
_legacy_open = frozenset(request for group in _data["legacy_open"] for request in group["requests"])
_open_in_development = frozenset((request.split(" ", 1)[0], shape(request.split(" ", 1)[1])) for request in _data["open_in_development"])
_enforce = frozenset(_data["enforce"])


def who_may_call(method, route, production=True):
    """Who gets as far as the route for this request: "anyone", "device_key", "session", "signed_in", a sorted list
    of roles, or None when no line of the file matches it."""
    asked = shape(route)
    if not production and (method, asked) in _open_in_development:
        return "anyone"
    return _decide(_all_lines, method, asked)


def limit_for(method, route):
    """(max, seconds) when this request is one of the public_restricted requests, else None."""
    return _limits_table.get(("GET" if method == "HEAD" else method, shape(route)))


def deciding_line(method, route):
    """The name of the line of the file that decides this request ("paths GET /api", "free GET /"), or None."""
    line = _best(_all_lines, method, shape(route))
    return None if line is None else line[0]


def line_names():
    """The name of every line of the file that can decide a request."""
    return {line[0] for line in _all_lines}


def listed_as(method, route):
    """The names of the lines that say something about this request, for a message or a report."""
    names = [] if deciding_line(method, route) is None else [deciding_line(method, route)]
    if (method, shape(route)) in _open_in_development:
        names.append("open_in_development")
    return names


def enforced(caller):
    """Whether the file is enforced for this caller: "anonymous" or a role."""
    return caller in _enforce


def enforcing():
    """Whether the file is enforced for anyone at all."""
    return bool(_enforce)


def legacy_open_groups():
    """The legacy_open groups: [{owner, requests}]."""
    return [dict(group) for group in _data["legacy_open"]]
