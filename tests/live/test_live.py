"""Live 3D server: the stepper matches the batch runner, drop-ins work, and the WebSocket round-trips."""

import base64
import json
import os
import socket
import struct
import threading

from crosswalk.controller import get_controller
from crosswalk.live import accept_key, encode_frame, serve
from crosswalk.sim import profile_for, scenario
from crosswalk.sim.live import LiveSession, LiveSim
from crosswalk.sim.runner import run


def test_live_ticks_match_batch_runner():
    sc = scenario("senior_zone_30m")
    sc["duration_s"] = 7200.0  # LiveSim uses the long live duration; arrivals in the first minutes are identical
    batch = run(sc, get_controller("adaptive_A"), profile_for("KR", sc), 4, log_window=(0, 300))
    live = LiveSim("senior_zone_30m", "adaptive_A", "KR", 4)
    for want in batch.ticks:
        got = live.step()
        assert got["phase"] == want["phase"] and got["time_left_s"] == want["time_left_s"]
        assert [p["id"] for p in got["peds"]] == [p["id"] for p in want["peds"]]
        assert all(abs(a["pos_m"] - b["pos_m"]) <= 0.006 for a, b in zip(got["peds"], want["peds"]))


def test_session_lockstep_and_injection_reach_every_controller():
    s = LiveSession("quiet_night", ["fixed", "adaptive_A"], "KR", 2)
    s.step_until(5.0)
    ids = s.inject("wheelchair", 1)
    assert len(ids) == 1
    for _ in range(3):
        frame = s.step_until(s.t + 0.1)[0]
    a, b = frame
    pa = [p for p in a["peds"] if p["id"] == ids[0]][0]
    pb = [p for p in b["peds"] if p["id"] == ids[0]][0]
    assert pa["kind"] == pb["kind"] == "mobility_aid" and pa["side"] == pb["side"] == 1
    assert pa["speed_mps"] == pb["speed_mps"] == 0.7
    assert len(s.inject("group", 0)) == 4


def test_injected_slow_walker_gets_served_and_crosses():
    s = LiveSession("quiet_night", ["adaptive_A"], "KR", 3)
    pid = s.inject("slow_walker", 0)[0]
    seen = set()
    for frame in s.step_until(240.0, max_ticks=5000):
        for p in frame[0]["peds"]:
            if p["id"] == pid:
                seen.add(p["zone"])
    assert {"approach", "waiting_near", "crosswalk", "done"} <= seen


def _ws_client(port):
    sock = socket.create_connection(("127.0.0.1", port), timeout=10)
    key = base64.b64encode(os.urandom(16)).decode()
    sock.sendall((f"GET /ws HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                  f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
    f = sock.makefile("rb")
    status = f.readline()
    headers = {}
    while (line := f.readline()) not in (b"\r\n", b""):
        k, _, v = line.decode().partition(":")
        headers[k.strip().lower()] = v.strip()
    assert b"101" in status and headers["sec-websocket-accept"] == accept_key(key)
    return sock, f


def _send(sock, obj):
    data = json.dumps(obj).encode()
    mask = os.urandom(4)
    head = bytes([0x81]) + (bytes([0x80 | len(data)]) if len(data) < 126 else bytes([0x80 | 126]) + struct.pack(">H", len(data)))
    sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))


def _recv(f):
    h = f.read(2)
    n = h[1] & 0x7F
    if n == 126:
        n = struct.unpack(">H", f.read(2))[0]
    elif n == 127:
        n = struct.unpack(">Q", f.read(8))[0]
    return json.loads(f.read(n))


def test_websocket_round_trip():
    httpd = serve(0)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        sock, f = _ws_client(port)
        _send(sock, {"op": "start", "scenario": "commute_peak", "controllers": ["fixed", "adaptive_B"]})
        meta = _recv(f)
        assert meta["type"] == "meta" and [m["controller"] for m in meta["sims"]] == ["fixed", "adaptive_B"]
        _send(sock, {"op": "need", "until": 3.0})
        ticks = _recv(f)
        assert ticks["type"] == "ticks" and len(ticks["data"]) == 30 and len(ticks["data"][0]) == 2
        _send(sock, {"op": "inject", "kind": "child", "side": 1})
        inj = _recv(f)
        assert inj["type"] == "injected" and len(inj["ids"]) == 1
        _send(sock, {"op": "inject", "kind": "dragon", "side": 1})
        assert _recv(f)["type"] == "error"
        sock.close()
    finally:
        httpd.shutdown()


def test_frame_lengths():
    assert encode_frame(b"x" * 10)[1] == 10
    assert encode_frame(b"x" * 300)[1] == 126
    assert encode_frame(b"x" * 70000)[1] == 127
