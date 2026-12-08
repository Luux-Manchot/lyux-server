import copy
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lyux-server-api" / "src"))
import main as server_main  # noqa: E402
import admin_routes  # noqa: E402
from database import Base, get_db  # noqa: E402
from orm_models import User  # noqa: E402
from security import hash_password  # noqa: E402

client = TestClient(server_main.app)


@pytest.fixture(autouse=True)
def sqlite_test_database(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    monkeypatch.setattr(admin_routes, "SessionLocal", test_session_local)
    with Session(engine) as seed_db:
        seed_db.add(User(
            username="lyux-admin",
            display_name="Administrateur LyuX",
            role="admin",
            roles=["admin"],
            classe="Administration",
            room="ALL",
            status="active",
            is_active=True,
            is_supreme=True,
            password_hash=hash_password("LyuxAdmin2026!"),
        ))
        seed_db.commit()

    def override_get_db():
        with Session(engine) as session:
            yield session

    monkeypatch.setattr(admin_routes, "_STATE", copy.deepcopy(admin_routes._STATE))
    monkeypatch.setattr(server_main, "SYSTEM_SETTINGS", dict(server_main.SYSTEM_SETTINGS))
    server_main.app.dependency_overrides[get_db] = override_get_db
    try:
        yield
    finally:
        server_main.app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_auth_login_and_me():
    bad = client.post("/api/v1/auth/login", json={"username": "lyux-admin", "password": "wrong"})
    assert bad.status_code == 401

    ok = client.post("/api/v1/auth/login", json={"username": "lyux-admin", "password": "LyuxAdmin2026!"})
    assert ok.status_code == 200
    data = ok.json()
    assert "access_token" in data
    assert data["user"]["username"] == "lyux-admin"

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    assert me.status_code == 200
    assert me.json()["username"] == "lyux-admin"


def test_setup_get_and_save():
    res = client.get("/api/v1/setup")
    assert res.status_code == 200
    assert "school_name" in res.json()

    tok = client.post(
        "/api/v1/auth/login",
        json={"username": "lyux-admin", "password": "LyuxAdmin2026!"},
    ).json()["access_token"]
    save = client.post(
        "/api/v1/setup",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "school_name": "Lycée Jean Moulin",
            "uai_code": "0690001A",
            "academy": "Lyon",
            "domain": "lyux.lan",
            "admin_email": "contact@flowcrea.fr",
            "enrollment_enabled": True,
            "auto_update": True,
            "update_window": "22:00 – 05:00",
            "apply_topology": False,
        },
    )
    assert save.status_code == 200
    assert save.json()["setup"]["configured"] is True
    assert save.json()["setup"]["school_name"] == "Lycée Jean Moulin"
    stored = client.get("/api/v1/setup")
    assert stored.status_code == 200
    assert stored.json()["school_name"] == "Lycée Jean Moulin"


def test_roles_releases_integrations_dashboard():
    tok = client.post(
        "/api/v1/auth/login",
        json={"username": "lyux-admin", "password": "LyuxAdmin2026!"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {tok}"}
    assert client.get("/api/v1/roles", headers=headers).status_code == 200
    assert client.get("/api/v1/releases").status_code == 200
    assert client.get("/api/v1/integrations/status").status_code == 200
    assert client.get("/api/v1/dashboard/summary").status_code == 200
    metrics = client.get("/api/v1/system/metrics")
    assert metrics.status_code == 200
    assert "cpu_cores" in metrics.json()
    assert "disk" in metrics.json()
