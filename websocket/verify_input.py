#!/usr/bin/env python3
"""Verify what the websocket service keeps and sends on from one client's move and tag events: a move is kept and
sent to every player only when x and y are finite numbers of a sane size, and a move or tag that is not a JSON object
is ignored without an error.

Usage:  python verify_input.py        (from this folder, with requirements.txt installed)
Exit:   0 all checks passed, 1 otherwise.
"""
import importlib.util, os, sys
spec = importlib.util.spec_from_file_location("websocket_service", os.path.join(os.path.dirname(os.path.abspath(__file__)), "websocket.py"))
ws = importlib.util.module_from_spec(spec); spec.loader.exec_module(ws)
fails = []
def check(label, cond):
    print(("PASS  " if cond else "FAIL  ") + label)
    if not cond: fails.append(label)
a = ws.socketio.test_client(ws.app); b = ws.socketio.test_client(ws.app)
a.get_received(); b.get_received()
sid_a = [s for s in ws.players][0]
big = "A" * 200000
a.emit("move", {"x": big, "y": {"nested": [1, 2, 3]}})
got = b.get_received()
sent = any(big in str(m["args"]) for m in got)
check("a string x is not kept or sent to other players", ws.players[sid_a]["x"] != big and not sent)
for bad in ("text", None, [1, 2], {"x": float("nan"), "y": 1}, {"x": True, "y": 1}, {"x": 1e308, "y": 1}):
    try:
        a.emit("move", bad); ok = True
    except Exception as e:
        ok = False
    check(f"move {str(bad)[:30]!r} is ignored without an error, position unchanged", ok and ws.players[sid_a] == {"x": 100, "y": 100})
a.emit("move", {"x": 250.5, "y": 40})
check("a numeric move is kept", ws.players[sid_a] == {"x": 250.5, "y": 40})
check("and sent to the other player", any(m["name"] == "player_update" for m in b.get_received()))
for bad in ("text", None, 5):
    try:
        a.emit("tag", bad); ok = True
    except Exception:
        ok = False
    check(f"tag {bad!r} is ignored without an error", ok)
print("\n%d failed" % len(fails) if fails else "\nall checks passed"); sys.exit(1 if fails else 0)
