import importlib.util
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

BASE_DIR = Path(__file__).resolve().parents[2]
API_SRC = BASE_DIR / "lyux-server" / "lyux-server-api" / "src"
if str(API_SRC) not in sys.path:
    sys.path.insert(0, str(API_SRC))


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    spec.loader.exec_module(module)
    return module


import main as api_main
import admin_routes

role_detector = load_module("role_detector", BASE_DIR / "lyux-desktop" / "applications" / "welcome" / "src" / "role_detector.py")
system_info = load_module("system_info", BASE_DIR / "lyux-desktop" / "applications" / "report" / "src" / "system_info.py")
hardware = load_module("hardware", BASE_DIR / "lyux-desktop" / "applications" / "enrollment" / "src" / "hardware.py")

client = TestClient(api_main.app)


def _admin_headers():
    tok = admin_routes._sign_token({"sub": "lyux-admin", "roles": ["admin"], "exp": int(time.time()) + 3600})
    return {"Authorization": f"Bearer {tok}"}


class TestLyuXServerAPI:
    def test_health_endpoint(self):
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "LyuX" in data["project"]

    def test_list_rooms(self):
        response = client.get("/api/v1/rooms")
        assert response.status_code == 200
        rooms = response.json()
        by_id = {r["id"]: r for r in rooms}
        assert "C14" in by_id
        assert "B204" in by_id
        assert by_id["C14"]["profile"] == "nsi"

    def test_otp_generation_and_enrollment_flow(self):
        otp_req = {"admin_user": "lyux-admin", "room_id": "C14", "validity_minutes": 15}
        resp_otp = client.post("/api/v1/enroll/generate-otp", headers=_admin_headers(), json=otp_req)
        assert resp_otp.status_code == 200
        otp_code = resp_otp.json()["otp_code"]

        enroll_req = {
            "otp_code": otp_code,
            "room_id": "C14",
            "mac_address": "00:11:22:33:44:55",
            "is_teacher_pc": False,
        }
        resp_enroll = client.post("/api/v1/enroll/validate-otp", json=enroll_req)
        assert resp_enroll.status_code == 200
        data_enroll = resp_enroll.json()
        assert data_enroll["status"] == "enrolled"
        assert "c14-" in data_enroll["hostname"]
        assert data_enroll["room_profile"] == "nsi"

    def test_dashboard_html(self):
        response = client.get("/", headers={"Host": "localhost"})
        assert response.status_code == 200
        assert "LyuX Administration" in response.text

    def test_machines_and_control(self):
        resp = client.get("/api/v1/machines")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

        lock_req = {"room_id": "B204", "action": "lock", "message_text": "Attention svp"}
        resp_lock = client.post("/api/v1/control/lock-room", headers=_admin_headers(), json=lock_req)
        assert resp_lock.status_code == 200
        assert resp_lock.json()["action"] == "lock"

        client.post(
            "/api/v1/users/create",
            headers=_admin_headers(),
            json={
                "username": "lucas.martin",
                "first_name": "Lucas",
                "last_name": "Martin",
                "role": "eleve",
                "classe": "1G1",
            },
        )
        reset_req = {"username": "lucas.martin"}
        resp_reset = client.post("/api/v1/control/reset-password", headers=_admin_headers(), json=reset_req)
        assert resp_reset.status_code == 200
        assert "new_password" in resp_reset.json()
