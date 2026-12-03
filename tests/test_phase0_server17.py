import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
API_SRC = REPO_ROOT / "lyux-server-api" / "src"
if str(API_SRC) not in sys.path:
    sys.path.insert(0, str(API_SRC))

import pytest
from fastapi.testclient import TestClient


def test_phase0_1_no_conditional_authorization_or_dev_secret_fallback():
    for fname in ("main.py", "admin_routes.py"):
        txt = (API_SRC / fname).read_text(encoding="utf-8")
        assert "if authorization:" not in txt, f"{fname} contient encore 'if authorization:'"
        assert "lyux-dev-secret-change-in-production" not in txt or "raw == " in txt


def test_phase0_1_fail_fast_without_auth_secret():
    env = {k: v for k, v in os.environ.items() if k != "LYUX_AUTH_SECRET"}
    res = subprocess.run(
        [sys.executable, "-c", f"import sys; sys.path.insert(0, r'{API_SRC}'); import admin_routes"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert res.returncode != 0
    assert "LYUX_AUTH_SECRET" in (res.stderr + res.stdout)


def test_phase0_1_write_routes_require_401_and_403_and_preseed_hardened(tmp_path, monkeypatch):
    monkeypatch.setenv("LYUX_AUTH_SECRET", "test-secret-for-unit-tests-only-32chars-min")
    import admin_routes
    import main as main_mod
    from database import Base, SessionLocal, engine
    from orm_models import User
    from security import hash_password

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        for uname, role, roles in (
            ("eleve.p0", "eleve", ["eleve"]),
        ):
            if db.query(User).filter(User.username == uname).first() is None:
                db.add(User(
                    username=uname,
                    display_name="Eleve P0",
                    role=role,
                    roles=roles,
                    password_hash=hash_password("ElevePass2026!"),
                    status="active",
                    is_active=True,
                ))
        db.commit()
    finally:
        db.close()

    client = TestClient(main_mod.app)

    # 1. Sans Authorization -> 401 sur routes protégées
    for method, url, body in (
        ("GET", "/api/v1/users", None),
        ("POST", "/api/v1/users/create", {"username": "x", "first_name": "a", "last_name": "b", "role": "eleve"}),
        ("POST", "/api/v1/control/lock-room", {"room_id": "B204", "action": "lock"}),
        ("POST", "/api/v1/buildings", {"id": "BAT-Z", "name": "Z"}),
        ("POST", "/api/v1/releases", {"version": "1.0.0"}),
    ):
        resp = client.request(method, url, json=body)
        assert resp.status_code == 401, f"{method} {url} -> {resp.status_code}"

    # 2. Avec jeton élève -> 403 sur routes admin
    tok = admin_routes._sign_token({
        "sub": "eleve.p0",
        "jti": "jti-p0-eleve",
        "iat": 9999999999,
        "exp": 9999999999,
    })
    resp_403 = client.post(
        "/api/v1/control/lock-room",
        headers={"Authorization": f"Bearer {tok}"},
        json={"room_id": "B204", "action": "lock"},
    )
    assert resp_403.status_code == 403

    # 3. Preseed durci
    preseed = client.get("/preseed.cfg").text
    assert "d-i user-setup/allow-password-weak boolean false" in preseed
    assert "LyuxAdmin2026!" not in preseed
