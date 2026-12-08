import importlib.util
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

API_MAIN_PATH = Path(__file__).resolve().parents[1] / "lyux-server-api" / "src" / "main.py"
_spec = importlib.util.spec_from_file_location("lyux_server_api_main_ssh_test", API_MAIN_PATH)
server_main = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(server_main)

import admin_routes


def _make_auth_header(username: str, is_supreme: bool = False, role: str = "admin"):
    from database import SessionLocal
    from orm_models import User
    from security import hash_password

    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.username == username).first()
        if existing is None:
            db.add(
                User(
                    username=username,
                    display_name=username.title(),
                    password_hash=hash_password("TestPass123!"),
                    role=role,
                    roles=[role],
                    is_active=True,
                    is_supreme=is_supreme,
                    status="active",
                )
            )
            db.commit()
    finally:
        db.close()

    token = admin_routes._sign_token({"sub": username, "exp": 9999999999})
    return {"Authorization": f"Bearer {token}"}


def test_ssh_ca_endpoint_returns_public_key_only():
    client = TestClient(server_main.app)
    with patch.object(admin_routes, "get_ssh_ca_public_key", return_value="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITest lyux-ssh-ca"):
        res = client.get("/api/v1/client/ssh-ca")
    assert res.status_code == 200
    data = res.json()
    assert data["algorithm"] == "ssh-ed25519"
    assert data["public_key"].startswith("ssh-ed25519 ")


def test_ssh_exec_forbidden_for_non_admin():
    client = TestClient(server_main.app)
    headers = _make_auth_header("prof.ssh", is_supreme=False, role="enseignant")
    res = client.post(
        "/api/v1/parc/ssh/exec",
        headers=headers,
        json={"room_id": "C14", "command": "uptime"},
    )
    assert res.status_code == 403


def test_ssh_exec_uses_connected_actor_and_records_audit(monkeypatch):
    client = TestClient(server_main.app)
    admin_routes.set_machine_ssh_enabled("C14-SSH-TEST", True)

    from database import SessionLocal
    from crud import enroll_machine, get_machine

    db = SessionLocal()
    try:
        if get_machine(db, "C14-SSH-TEST") is None:
            enroll_machine(
                db,
                {
                    "hostname": "C14-SSH-TEST",
                    "room_id": "C14",
                    "building_id": "C",
                    "ip_address": "192.168.10.99",
                    "role": "eleve",
                    "status": "online",
                },
            )
            db.commit()
    finally:
        db.close()

    headers = _make_auth_header("supreme.test", is_supreme=True, role="admin")
    captured = {}

    def fake_exec_batch(keys_dir, targets, username, command, timeout=15):
        captured["targets"] = targets
        captured["username"] = username
        captured["command"] = command
        return [
            {
                "hostname": t["hostname"],
                "ip": t["ip"],
                "ok": True,
                "exit_code": 0,
                "stdout": "up 10 min",
                "stderr": "",
                "duration_ms": 12,
            }
            for t in targets
        ]

    monkeypatch.setattr(admin_routes, "exec_ssh_batch", fake_exec_batch)

    res = client.post(
        "/api/v1/parc/ssh/exec",
        headers=headers,
        json={"hostnames": ["C14-SSH-TEST"], "command": "uptime"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["actor"] == "supreme.test"
    assert body["is_supreme"] is True
    assert captured["username"] == "supreme.test"
    assert captured["targets"] == [{"hostname": "C14-SSH-TEST", "ip": "192.168.10.99"}]

    audit_res = client.get("/api/v1/parc/ssh/audit", headers=headers)
    assert audit_res.status_code == 200
    assert any(entry["actor"] == "supreme.test" and entry["command"] == "uptime" for entry in audit_res.json()["logs"])
