import importlib.util
from pathlib import Path

from fastapi.testclient import TestClient

API_MAIN_PATH = Path(__file__).resolve().parents[1] / "lyux-server-api" / "src" / "main.py"
_spec = importlib.util.spec_from_file_location("lyux_server_api_main_dp_test", API_MAIN_PATH)
server_main = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(server_main)

import admin_routes


def _admin_headers():
    from database import SessionLocal
    from orm_models import User
    from security import hash_password

    db = SessionLocal()
    try:
        if db.query(User).filter(User.username == "dp.admin").first() is None:
            db.add(
                User(
                    username="dp.admin",
                    display_name="DP Admin",
                    password_hash=hash_password("TestPass123!"),
                    role="admin",
                    roles=["admin"],
                    is_active=True,
                    is_supreme=True,
                    status="active",
                )
            )
            db.commit()
    finally:
        db.close()
    token = admin_routes._sign_token({"sub": "dp.admin", "exp": 9999999999})
    return {"Authorization": f"Bearer {token}"}


def test_desktop_policy_update_and_client_endpoint():
    client = TestClient(server_main.app)
    headers = _admin_headers()

    res = client.put(
        "/api/v1/profiles/desktop-policy",
        headers=headers,
        json={
            "login_theme": "breeze",
            "desktop_theme": "lyux-dark",
            "web_shortcuts": [{"name": "Pronote", "url": "https://pronote.lycee.fr"}],
            "kiosk_restrictions": {"lock_users_kcm": True, "disable_shell_access": True},
        },
    )
    assert res.status_code == 200, res.text
    dp = res.json()["desktop_policy"]
    assert dp["login_theme"] == "breeze"
    assert dp["desktop_theme"] == "lyux-dark"
    assert dp["kiosk_restrictions"]["disable_shell_access"] is True

    client_res = client.get("/api/v1/client/desktop-policy")
    assert client_res.status_code == 200
    cdp = client_res.json()["desktop_policy"]
    assert cdp["login_theme"] == "breeze"
    assert cdp["web_shortcuts"] == [{"name": "Pronote", "url": "https://pronote.lycee.fr"}]


def test_desktop_policy_rejects_invalid_shortcut_url():
    client = TestClient(server_main.app)
    headers = _admin_headers()
    res = client.put(
        "/api/v1/profiles/desktop-policy",
        headers=headers,
        json={"web_shortcuts": [{"name": "Bad", "url": "javascript:alert(1)"}]},
    )
    assert res.status_code == 400
