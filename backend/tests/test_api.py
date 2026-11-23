import importlib
import time
from fastapi.testclient import TestClient


def test_api_websocket_record_replay_and_safety(tmp_path, monkeypatch):
    monkeypatch.setenv("CSI_DATA_DIR", str(tmp_path))
    import csilab.app as module

    module = importlib.reload(module)
    with TestClient(module.app) as client:
        with client.websocket_connect("/ws") as ws:
            frame = ws.receive_json()
            assert (
                frame["mode"] == "simulation"
                and frame["packet"]["source"] == "simulation"
            )
            assert frame["status"] == "Unknown"
        assert client.post("/api/record", json={"action": "start"}).status_code == 400
        res = client.post("/api/record", json={"action": "start", "consent": True})
        assert res.status_code == 200
        sid = res.json()["id"]
        assert (
            client.post(
                "/api/mode", json={"mode": "replay", "recording": sid}
            ).status_code
            == 400
        )
        assert client.post("/api/label", json={"label": "Walking"}).status_code == 200
        time.sleep(0.2)
        client.post("/api/record", json={"action": "stop"})
        assert client.get("/api/recordings").json()[0]["id"] == sid
        content = client.get(f"/api/recordings/{sid}/jsonl")
        assert content.status_code == 200 and "simulation" in content.text
        assert (
            client.post(
                "/api/mode", json={"mode": "replay", "recording": sid}
            ).status_code
            == 200
        )
        assert client.post("/api/replay", json={"action": "pause"}).status_code == 200
        paused = client.get("/api/state").json()
        assert paused["replay_paused"] and paused["status"] == "Unknown"
        assert client.post("/api/replay", json={"action": "resume"}).status_code == 200
        time.sleep(0.1)
        state = client.get("/api/state").json()
        assert state["mode"] == "replay" and state["packet"]["source"] == "simulation"
        assert (
            client.post(
                "/api/record", json={"action": "start", "consent": True}
            ).status_code
            == 400
        )
        assert (
            client.post(
                "/api/mode", json={"mode": "hardware", "port": "/etc/passwd"}
            ).status_code
            == 400
        )
        assert (
            client.post("/api/label", json={"label": "Fabricated"}).status_code == 422
        )
        assert (
            client.post(
                "/api/calibrate", json={}, headers={"origin": "https://evil.example"}
            ).status_code
            == 403
        )
        assert client.post("/api/settings", json={"threshold": 100}).status_code == 422
        module.engine.last_received = time.monotonic() - 2
        stale = module.engine.snapshot()
        assert stale["stale"] and stale["status"] == "Unknown" and stale["rate"] == 0


def test_serial_transport_and_reboot(tmp_path, monkeypatch):
    """Real pyserial through a pseudo-terminal; frames are synthetic, not RF evidence."""
    import os
    import json
    from types import SimpleNamespace
    import pytest

    if os.name != "posix":
        pytest.skip("Pseudo-terminal transport requires POSIX")
    monkeypatch.setenv("CSI_DATA_DIR", str(tmp_path))
    import csilab.app as module

    module = importlib.reload(module)
    master, slave = os.openpty()
    device = os.ttyname(slave)
    monkeypatch.setattr(
        module.list_ports,
        "comports",
        lambda: [SimpleNamespace(device=device, description="Synthetic PTY")],
    )

    def send(seq, t):
        row = {
            "type": "csi",
            "version": 1,
            "layout": "lltf-64",
            "seq": seq,
            "timestamp_us": t,
            "rssi": -45,
            "channel": 6,
            "sig_mode": 0,
            "cwb": 0,
            "secondary_channel": 0,
            "iq": [3, 4] * 64,
        }
        os.write(master, (json.dumps(row) + "\n").encode())

    try:
        with TestClient(module.app) as client:
            assert (
                client.post(
                    "/api/mode", json={"mode": "hardware", "port": device}
                ).status_code
                == 200
            )
            send(50, 5000000)
            for _ in range(20):
                state = client.get("/api/state").json()
                if state.get("packet"):
                    break
                time.sleep(0.05)
            assert (
                state["packet"]["source"] == "hardware"
                and state["packet"]["amplitude"] == [5.0] * 51
            )
            client.post("/api/record", json={"action": "start", "consent": True})
            send(0, 100000)
            for _ in range(20):
                state = client.get("/api/state").json()
                if state.get("packet", {}).get("seq") == 0:
                    break
                time.sleep(0.05)
            assert state["recording"] is None and state["status"] == "Unknown"
            assert any("restarted" in e["text"] for e in state["events"])
    finally:
        os.close(master)
        os.close(slave)
