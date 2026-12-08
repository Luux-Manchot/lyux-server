import sys
from pathlib import Path

API_SRC = Path(__file__).resolve().parents[1] / "lyux-server-api" / "src"
if str(API_SRC) not in sys.path:
    sys.path.insert(0, str(API_SRC))

import admin_routes
import profiles
import system_settings


def test_system_settings_persists_to_disk(tmp_path):
    cfg = tmp_path / "system_settings.json"
    loaded = system_settings.load_settings(cfg)
    assert loaded["desktop_defaults_version"] == 1
    loaded["lyux_version"] = "2.1.0"
    system_settings.save_settings(loaded, cfg)

    reloaded = system_settings.load_settings(cfg)
    assert reloaded["lyux_version"] == "2.1.0"


def _admin_headers(_api_client):
    import time
    tok = admin_routes._sign_token({"sub": "lyux-admin", "roles": ["admin"], "exp": int(time.time()) + 3600})
    return {"Authorization": f"Bearer {tok}"}


def test_profiles_layer_resolution_and_validation(api_client):
    headers = _admin_headers(api_client)

    bad = api_client.post(
        "/api/v1/profiles",
        headers=headers,
        json={
            "id": "test-bad-theme",
            "name": "Bad",
            "desktop_theme": "nonexistent-theme",
        },
    )
    assert bad.status_code == 400

    bad_sddm = api_client.post(
        "/api/v1/profiles",
        headers=headers,
        json={
            "id": "test-bad-sddm",
            "name": "Bad SDDM",
            "login_theme": "nonexistent-sddm",
        },
    )
    assert bad_sddm.status_code == 400

    resolved = profiles.resolve_effective_profile(
        admin_routes._STATE,
        username="lucas.martin",
        role="eleve",
    )
    assert resolved["login_theme"] == "lyux-sddm"
    assert resolved["lock_theme"] == "lyux-lock-default"
    assert resolved["desktop_theme_policy"] == "choice"
    assert resolved["desktop_defaults"]["taskbar_position"] == "bottom"


def test_user_preferences_get_put_and_locked_policy(api_client):
    headers = _admin_headers(api_client)

    get_res = api_client.get("/api/v1/users/lucas.martin/preferences")
    assert get_res.status_code == 200
    assert any(t["id"] == "bigsur-like" for t in get_res.json()["approved_themes"])

    bad_put = api_client.put(
        "/api/v1/users/lucas.martin/preferences",
        headers=headers,
        json={"desktop_theme": "hacker-theme"},
    )
    assert bad_put.status_code == 400

    ok_put = api_client.put(
        "/api/v1/users/lucas.martin/preferences",
        headers=headers,
        json={"desktop_theme": "bigsur-like"},
    )
    assert ok_put.status_code == 200
    assert ok_put.json()["preferences"]["desktop_theme"] == "bigsur-like"

    # When profile locks desktop_theme_policy, PUT returns 403
    profs, _ = profiles.ensure_profiles_state(admin_routes._STATE)
    orig_pol = profs["global-socle"].get("desktop_theme_policy", "choice")
    profs["global-socle"]["desktop_theme_policy"] = "locked"
    try:
        locked_put = api_client.put(
            "/api/v1/users/lucas.martin/preferences",
            headers=headers,
            json={"desktop_theme": "lyux-dark"},
        )
        assert locked_put.status_code == 403
    finally:
        profs["global-socle"]["desktop_theme_policy"] = orig_pol
