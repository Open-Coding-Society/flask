#!/usr/bin/env python3
"""Work out the fewest path rules that give every request the level it has today.

model/dataconfigs/permissions.json gives a path and a method to "signed_in" or a group of roles, and that covers every
path under it until a deeper path says something else. This module finds the fewest such rules for a set of requests
whose levels are known. It is used by rbac_reconcile.py to write a first policy file, and it is the way the committed
file was written from the lists it replaced.

A request that is open to anyone, a session page or a device route is never given by a rule: it is written out by
itself, so that a new route can not become one of them by sitting under a path. Such a request is level EXACT here.

The segments are read as model/permissions.shape reads them (verify_permissions.py checks that the two agree).
"""
EXACT = "exact"
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")


def shape(route):
    """A route as its segments, every variable written "{}". A trailing slash stays: "/a/" is not "/a"."""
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


class _Node:
    def __init__(self):
        self.below, self.level, self.path = {}, None, ""


def _fits(line, asked):
    return len(line) <= len(asked) and all(a == "{}" or a == b for a, b in zip(line, asked))


def _specificity(line):
    return (len(line), [part != "{}" for part in line])


def _resolve(rules, exact, method, asked):
    """The level these rules and exact requests give a request: the most specific line that matches decides."""
    best = None
    for path, level in rules.get(method, {}).items():
        line = shape(path)
        if _fits(line, asked) and (best is None or _specificity(line) > best[0]):
            best = (_specificity(line), level)
    for line in exact.get(method, ()):
        if len(line) == len(asked) and _fits(line, asked) and (best is None or _specificity(line) > best[0]):
            best = (_specificity(line), EXACT)
    return best and best[1]


def _solve(node, inherited, top, done):
    """(cost, rules) for the tree below node, given the level written above it; None when it cannot be done."""
    key = (id(node), inherited)
    if key in done:
        return done[key]
    options = [None]
    if not top and node.level != EXACT:
        stack = [node]
        while stack:
            below = stack.pop()
            if below.level not in (None, EXACT) and below.level not in options:
                options.append(below.level)
            stack.extend(below.below[name] for name in sorted(below.below))
    best = None
    for written in options:
        here = written if written is not None else inherited
        if node.level not in (None, EXACT) and node.level != here:
            continue
        cost, rules, possible = (1 if written is not None else 0), ([(node.path, written)] if written is not None else []), True
        for name in sorted(node.below):
            answer = _solve(node.below[name], here, False, done)
            if answer is None:
                possible = False
                break
            cost += answer[0]
            rules += answer[1]
        if possible and (best is None or cost < best[0]):
            best = (cost, rules)
    done[key] = best
    return best


def fewest_rules(levels):
    """{"METHOD /route": level} to {method: {path: level}}, with level "signed_in", a tuple of roles, or EXACT.

    Only the levels that are not EXACT come out as rules. Every request resolves to its own level when the rules and
    the EXACT requests are read together (a request given by a rule, or by itself).
    """
    trees, exact = {}, {}
    for request, level in levels.items():
        method, route = request.split(" ", 1)
        node = trees.setdefault(method, _Node())
        for segment in shape(route):
            path = node.path + "/" + segment
            node = node.below.setdefault(segment, _Node())
            node.path = path
        if node.level not in (None, level):
            raise ValueError(f"{request} shares its path with a request at another level")
        node.level = level
        if level == EXACT:
            exact.setdefault(method, []).append(shape(route))
    rules = {method: dict(_solve(tree, None, True, {})[1]) for method, tree in trees.items()}
    # A fixed path beside a variable one ("/user/class" beside "/user/{}") can fall to the variable's line, whether
    # that is a rule or an exact request. Such a request gets a line of its own. A rule that a deeper line has taken
    # over completely decides nothing and is dropped.
    for _ in range(5):
        wrong = [request for request, level in levels.items() if level != EXACT
                 and _resolve(rules, exact, request.split(" ", 1)[0], shape(request.split(" ", 1)[1])) != level]
        if not wrong:
            break
        for request in wrong:
            method, route = request.split(" ", 1)
            rules.setdefault(method, {})["/" + "/".join(shape(route))] = levels[request]
    while True:
        used = set()
        for request, level in levels.items():
            method, route = request.split(" ", 1)
            asked = shape(route)
            best = None
            for path in rules.get(method, {}):
                line = shape(path)
                if _fits(line, asked) and (best is None or _specificity(line) > best[0]):
                    best = (_specificity(line), (method, path))
            if level == EXACT and (best is None or _specificity(asked) >= best[0]):
                best = None
            if best:
                used.add(best[1])
        idle = [(method, path) for method, by_path in rules.items() for path in by_path if (method, path) not in used]
        if not idle:
            return rules
        for method, path in idle:
            del rules[method][path]
