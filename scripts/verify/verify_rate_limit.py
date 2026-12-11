#!/usr/bin/env python3
"""Verify the visitor rate limit (api/rate_limit.py) on a small app, with the real permissions.json.

  1. Who a visitor is: the client address, believed from X-Real-IP only when the peer is a private or loopback address.
  2. The window: a request over its limit waits, an older one drops out, visitors and requests are counted apart.
  3. In a request: a public_restricted request is refused with 429 and a Retry-After once over its limit, whoever asks,
     and a request with no limit never is.
  4. The counts forget quiet visitors, so they can not grow without end.

The routes of the small app are named as the file names real ones, so the real limits apply. Nothing here is a route of
the application. Visitor addresses are from the documentation ranges, and the one peer that stands for the public
internet is 8.8.8.8, used only as text: nothing connects to it.

Usage:  python scripts/verify/verify_rate_limit.py        (from the flask repo root; a few seconds)
Exit:   0 all checks passed, 1 otherwise.
"""
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
os.chdir(REPO)
sys.path.insert(0, REPO)
os.environ.setdefault("SECRET_KEY", "verify-rate-limit")

from flask import Flask, request

from api import rate_limit
from model import permissions

_failures = []
PUBLIC = "8.8.8.8"  # a peer on the public internet, as text only


def check(label, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + label + (f"   [{detail}]" if detail and not cond else ""))
    if not cond:
        _failures.append(label)


def address(peer, forwarded=None):
    """What client_address says for a request from this peer, with this X-Real-IP."""
    app = Flask("verify_rate_limit_address")
    with app.test_request_context("/", environ_overrides={"REMOTE_ADDR": peer}, headers={"X-Real-IP": forwarded} if forwarded is not None else {}):
        return rate_limit.client_address()


def main():
    # ---- 1. who a visitor is
    check("a request from the proxy on a private address is the visitor named in X-Real-IP", address("10.0.0.5", "203.0.113.7") == "203.0.113.7")
    check("so is one from loopback, and one from a private IPv6 address", address("127.0.0.1", "203.0.113.7") == "203.0.113.7" and address("fd00::1", "2001:db8::7") == "2001:db8::7")
    check("a request from a public address is never believed about X-Real-IP", address(PUBLIC, "203.0.113.7") == PUBLIC and address("2001:4860:4860::8888", "203.0.113.7") == "2001:4860:4860::8888")
    check("with no header the visitor is the peer", address("10.0.0.5") == "10.0.0.5" and address(PUBLIC) == PUBLIC)
    check("a header that is not an address is ignored", address("10.0.0.5", "not-an-address") == "10.0.0.5" and address("10.0.0.5", "  ") == "10.0.0.5")
    check("a header with spaces around the address is read", address("10.0.0.5", " 203.0.113.7 ") == "203.0.113.7")

    # ---- 2. the window
    wait = rate_limit.seconds_to_wait
    rate_limit._recent.clear()
    key = ("203.0.113.7", "GET", "/fake-test/window")
    check("up to the limit a request is allowed and counted", wait(key, 2, 10, now=100.0) == 0 and wait(key, 2, 10, now=101.0) == 0)
    over = wait(key, 2, 10, now=105.0)
    check("one over the limit waits until the oldest request leaves the window, and is not counted", 5 <= over <= 6 and wait(key, 2, 10, now=105.0) == over, str(over))
    check("when the oldest has left the window a request is allowed again", wait(key, 2, 10, now=110.5) == 0)
    check("another visitor and another request are counted apart",
          wait(("203.0.113.8", "GET", "/fake-test/window"), 2, 10, now=105.0) == 0 and wait(("203.0.113.7", "POST", "/fake-test/window"), 2, 10, now=105.0) == 0)

    # ---- 3. in a request
    rate_limit._recent.clear()
    app = Flask("verify_rate_limit")
    app.config.update(SECRET_KEY="verify-rate-limit", TESTING=True)
    app.before_request(rate_limit.check_limit)
    hits = {"limited": 0, "free": 0}

    @app.route("/api/ainpc/test", methods=["GET", "POST"])  # public_restricted GET only, 60 a minute
    def limited():
        hits["limited"] += 1
        return "answered"

    @app.route("/api/feedback/", methods=["POST"])  # public_restricted, 5 an hour
    def feedback():
        return "answered"

    @app.route("/api/ainpc/status/<name>")  # public_restricted, whatever the variable is called
    def status(name):
        return "answered"

    @app.route("/api/fake-test-free")  # no limit
    def free():
        hits["free"] += 1
        return "answered"

    def call(path, visitor="203.0.113.7", method="GET", peer="10.0.0.5"):
        return app.test_client().open(path, method=method, environ_overrides={"REMOTE_ADDR": peer}, headers={"X-Real-IP": visitor})

    max_get, _ = permissions.limit_for("GET", "/api/ainpc/test")
    answers = [call("/api/ainpc/test").status_code for _ in range(max_get + 3)]
    check(f"a request is answered up to its limit ({max_get} a minute) and then refused with 429", answers[:max_get] == [200] * max_get and answers[max_get:] == [429] * 3, str(answers[-5:]))
    refused = call("/api/ainpc/test")
    body = refused.get_json()
    check("the refusal is JSON that says to try again, with a Retry-After of at least a second",
          refused.status_code == 429 and body["error"] == "Too Many Requests" and "Try again" in body["message"] and int(refused.headers["Retry-After"]) >= 1, str(body))
    check("a different visitor is not refused", call("/api/ainpc/test", visitor="203.0.113.8").status_code == 200)
    check("a visitor from a public address can not take another's address: it is counted as itself, and the other is still refused",
          call("/api/ainpc/test", visitor="203.0.113.7", peer=PUBLIC).status_code == 200 and call("/api/ainpc/test").status_code == 429)
    check("a request that is not limited is never refused, however many are made",
          {call("/api/fake-test-free").status_code for _ in range(150)} == {200} and hits["free"] == 150)
    check("a method with no limit on the same path is left alone: only GET /api/ainpc/test is public_restricted",
          permissions.limit_for("POST", "/api/ainpc/test") is None and {call("/api/ainpc/test", method="POST", visitor="203.0.113.50").status_code for _ in range(70)} == {200})

    max_feedback, seconds_feedback = permissions.limit_for("POST", "/api/feedback/")
    feedback_answers = [call("/api/feedback/", method="POST", visitor="203.0.113.60").status_code for _ in range(max_feedback + 1)]
    check(f"the feedback form allows {max_feedback} posts in {seconds_feedback // 60} minutes from one visitor, then refuses",
          feedback_answers == [200] * max_feedback + [429] and int(call("/api/feedback/", method="POST", visitor="203.0.113.60").headers["Retry-After"]) > 60)
    max_status, _ = permissions.limit_for("GET", "/api/ainpc/status/<session_id>")
    check("the limit of a route with a variable counts every value of it together",
          [call(f"/api/ainpc/status/s{n}", visitor="203.0.113.70").status_code for n in range(max_status + 1)] == [200] * max_status + [429])
    check("HEAD counts as GET, and OPTIONS is not counted", call("/api/ainpc/test", method="HEAD", visitor="203.0.113.80").status_code == 200
          and [call("/api/ainpc/test", method="OPTIONS", visitor="203.0.113.81").status_code != 429 for _ in range(max_get + 3)] == [True] * (max_get + 3))
    with app.test_request_context("/nowhere"):
        check("a request with no route is left to Flask: the limit has nothing to say", rate_limit.check_limit() is None)

    # ---- 4. forgetting
    rate_limit._recent.clear()
    most = rate_limit._MOST_KEPT
    rate_limit._MOST_KEPT = 20
    try:
        for n in range(15):
            wait(("198.51.100.%d" % n, "GET", "/fake-test/old"), 1, 5, now=0.0)
        for n in range(10):
            wait(("198.51.100.%d" % (100 + n), "GET", "/fake-test/new"), 1, 5, now=100.0)
        check("visitors gone quiet are forgotten once there are too many to keep, and the recent ones are not", len(rate_limit._recent) == 10
              and all(k[2] == "/fake-test/new" for k in rate_limit._recent), str(len(rate_limit._recent)))
    finally:
        rate_limit._MOST_KEPT = most
        rate_limit._recent.clear()

    print(f"\n{len(_failures)} failed" if _failures else "\nall checks passed")
    sys.exit(1 if _failures else 0)


main()
