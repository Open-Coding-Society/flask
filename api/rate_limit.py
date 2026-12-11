"""A limit on how often one visitor may make each of the requests permissions.json lists as public_restricted.

Those requests are open to anyone on purpose, but each runs something that costs (an AI provider's credit, a GitHub
issue). The file gives each one a limit in "rate_limits": at most "max" requests in "seconds". This runs before every
request (api/access.py puts it first) and refuses one over its limit with 429 and a Retry-After, whether or not the
caller has an account.

Who a visitor is: the client address. Flask sits behind nginx, which passes the address it saw as X-Real-IP, so that
header is believed only when the request itself comes from an address that is not on the public internet (loopback or
private: the proxy). A request that reaches Flask from a public address is never believed about its own header, so it can not give itself a new address.

The counts are kept in this process, as the limit for guests is (api/authorize.py): with several workers a visitor can
make that many requests on each. It stops one visitor flooding a route; it does not meter exactly.
"""
import ipaddress
import threading
import time
from collections import deque

from flask import jsonify, request

from model import permissions

_recent = {}  # (address, method, route) -> (when recent requests were made, the window in seconds)
_lock = threading.Lock()
_MOST_KEPT = 5000  # visitors and requests counted at once, before the quiet ones are forgotten


def client_address():
    """The address of whoever made this request: X-Real-IP when a proxy on a private address sent it, else the peer."""
    peer = request.remote_addr or ""
    try:
        peer_address = ipaddress.ip_address(peer)
    except ValueError:
        return peer
    forwarded = (request.headers.get("X-Real-IP") or "").strip()
    if forwarded and not peer_address.is_global:  # loopback, private, link-local: the proxy, not the internet
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            pass
    return peer


def seconds_to_wait(key, limit, seconds, now=None):
    """0 when this request is allowed (and counted), else how many seconds until it would be."""
    now = time.monotonic() if now is None else now
    with _lock:
        times, _window = _recent.setdefault(key, (deque(), seconds))
        while times and now - times[0] >= seconds:
            times.popleft()
        if len(times) >= limit:
            return max(1, int(seconds - (now - times[0])) + 1)
        times.append(now)
        if len(_recent) > _MOST_KEPT:
            for other in [k for k, (kept, window) in _recent.items() if not kept or now - kept[-1] >= window]:
                del _recent[other]
    return 0


def check_limit():
    """Before every request: refuse one over its limit. Only the public_restricted requests have one."""
    if request.method == "OPTIONS" or request.url_rule is None:
        return None
    limit = permissions.limit_for(request.method, request.url_rule.rule)
    if limit is None:
        return None
    maximum, seconds = limit
    wait = seconds_to_wait((client_address(), request.method, request.url_rule.rule), maximum, seconds)
    if wait == 0:
        return None
    return (jsonify({"message": f"Too many requests. Try again in {wait} seconds.", "data": None, "error": "Too Many Requests"}),
            429, {"Retry-After": str(wait)})
