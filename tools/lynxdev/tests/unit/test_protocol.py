"""SessionClient line-JSON protocol against a fake server, and the session registry."""
import json
import os
import socket
import threading

import pytest

from lynxdev import control
from lynxdev.control import ProtocolError, SessionClient, list_sessions


class FakeServer:
    """Answers each request with replies(req); a reply of None closes the connection."""

    def __init__(self, replies):
        self.replies = replies
        self.requests = []
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(1)
        self.port = self.srv.getsockname()[1]
        self.t = threading.Thread(target=self._run, daemon=True)
        self.t.start()

    def _run(self):
        conn, _ = self.srv.accept()
        f = conn.makefile("rwb")
        for line in f:
            req = json.loads(line)
            self.requests.append(req)
            rep = self.replies(req)
            if rep is None:
                break
            f.write((json.dumps(rep) + "\n").encode())
            f.flush()
        conn.close()
        self.srv.close()


def _echo(req):
    if req["cmd"] == "fail":
        return {"id": req["id"], "ok": False, "error": "boom"}
    return {"id": req["id"], "ok": True, "result": {"cmd": req["cmd"], "args": req["args"]}}


def test_call_sends_incrementing_ids_and_returns_result():
    srv = FakeServer(_echo)
    c = SessionClient(srv.port, timeout=5)
    assert c.call("run", frames=3) == {"cmd": "run", "args": {"frames": 3}}
    c.call("look")
    c.close()
    assert [r["id"] for r in srv.requests] == [1, 2]
    assert srv.requests[0] == {"id": 1, "cmd": "run", "args": {"frames": 3}}


def test_error_reply_raises_protocol_error():
    c = SessionClient(FakeServer(_echo).port, timeout=5)
    with pytest.raises(ProtocolError, match="boom"):
        c.call("fail")
    c.close()


def test_closed_connection_raises():
    c = SessionClient(FakeServer(lambda r: None).port, timeout=5)
    with pytest.raises(ProtocolError, match="closed"):
        c.call("x")
    c.close()


def test_close_with_stop_sends_quit():
    srv = FakeServer(_echo)
    c = SessionClient(srv.port, timeout=5)
    c.close(stop=True)
    srv.t.join(5)
    assert [r["cmd"] for r in srv.requests] == ["quit"]


def test_list_sessions_filters_dead_and_orders(tmp_path, monkeypatch):
    monkeypatch.setattr(control, "SESSIONS_DIR", tmp_path)
    dead_pid = 2 ** 22 + 12345
    assert not control._alive(dead_pid)
    (tmp_path / "b.json").write_text(json.dumps({"pid": os.getpid(), "started": 20, "n": "b"}))
    (tmp_path / "a.json").write_text(json.dumps({"pid": os.getpid(), "started": 10, "n": "a"}))
    (tmp_path / "dead.json").write_text(json.dumps({"pid": dead_pid, "started": 1}))
    (tmp_path / "bad.json").write_text("{not json")
    assert [s["n"] for s in list_sessions()] == ["a", "b"]
    assert not (tmp_path / "dead.json").exists()
    assert (tmp_path / "bad.json").exists()
