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

client = TestClient(server_main.app)


@pytest.fixture(autouse=True)
def sqlite_test_database(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    monkeypatch.setattr(admin_routes, "SessionLocal", sessionmaker(autocommit=False, autoflush=False, bind=engine))

    def override_get_db():
        with Session(engine) as session:
            yield session

    server_main.app.dependency_overrides[get_db] = override_get_db
    try:
        yield
    finally:
        server_main.app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_bootstrap_fresh_install_and_supreme_admin_protection(monkeypatch, tmp_path):
    monkeypatch.setenv("LYUX_FRESH_INSTALL", "true")
    state_file = tmp_path / "admin_state.json"

    monkeypatch.setattr(admin_routes, "STATE_FILE", state_file)
    monkeypatch.setattr(admin_routes, "_STATE", admin_routes._load_state())

    # 1. État initial vierge
    status_res = client.get("/api/v1/bootstrap/status")
    assert status_res.status_code == 200
    status_data = status_res.json()
    assert status_data["has_supreme_admin"] is False
    assert status_data["configured"] is False
    assert status_data["fresh_install"] is True

    # 2. Validation des champs lors de la création
    bad_pw = client.post(
        "/api/v1/bootstrap/supreme-admin",
        json={"username": "fondateur", "display_name": "Fondateur", "password": "123"},
    )
    assert bad_pw.status_code == 400

    # 3. Création du premier Administrateur Suprême
    ok = client.post(
        "/api/v1/bootstrap/supreme-admin",
        json={
            "username": "fondateur",
            "display_name": "Admin Fondateur",
            "email": "fondateur@lycee.fr",
            "password": "SuperPassword2026!",
        },
    )
    assert ok.status_code == 200, ok.text
    ok_data = ok.json()
    assert ok_data["user"]["username"] == "fondateur"
    assert ok_data["user"]["effective_role"] == "admin"
    assert ok_data["user"]["is_supreme"] is True
    supreme_token = ok_data["access_token"]

    # 4. Le bootstrap est verrouillé dès qu'un administrateur suprême existe
    second = client.post(
        "/api/v1/bootstrap/supreme-admin",
        json={
            "username": "pirate",
            "display_name": "Pirate",
            "password": "PiratePassword2026!",
        },
    )
    assert second.status_code == 403

    status_after = client.get("/api/v1/bootstrap/status").json()
    assert status_after["has_supreme_admin"] is True

    # 5. Création d'un second administrateur classique par le fondateur
    create_admin2 = client.post(
        "/api/v1/users/create",
        headers={"Authorization": f"Bearer {supreme_token}"},
        json={
            "username": "admin.secondaire",
            "first_name": "Jean",
            "last_name": "Second",
            "role": "admin",
            "password": "SecondAdmin2026!",
        },
    )
    assert create_admin2.status_code == 200, create_admin2.text

    login2 = client.post(
        "/api/v1/auth/login",
        json={"username": "admin.secondaire", "password": "SecondAdmin2026!"},
    )
    assert login2.status_code == 200
    admin2_token = login2.json()["access_token"]

    # 6. L'admin secondaire ne peut ni supprimer, ni rétrograder, ni désactiver, ni modifier le fondateur
    del_res = client.delete(
        "/api/v1/users/fondateur",
        headers={"Authorization": f"Bearer {admin2_token}"},
    )
    assert del_res.status_code == 403

    demote_res = client.put(
        "/api/v1/users/fondateur",
        headers={"Authorization": f"Bearer {admin2_token}"},
        json={"role": "eleve"},
    )
    assert demote_res.status_code == 403

    disable_res = client.put(
        "/api/v1/users/fondateur",
        headers={"Authorization": f"Bearer {admin2_token}"},
        json={"status": "disabled"},
    )
    assert disable_res.status_code == 403

    edit_other = client.put(
        "/api/v1/users/fondateur",
        headers={"Authorization": f"Bearer {admin2_token}"},
        json={"display_name": "Modifié par un autre"},
    )
    assert edit_other.status_code == 403

    reset_other = client.post(
        "/api/v1/control/reset-password",
        headers={"Authorization": f"Bearer {admin2_token}"},
        json={"username": "fondateur", "new_password": "HackedPassword2026!"},
    )
    assert reset_other.status_code == 403

    # 7. Le fondateur peut modifier son propre nom affiché, mais pas se rétrograder/désactiver
    self_edit = client.put(
        "/api/v1/users/fondateur",
        headers={"Authorization": f"Bearer {supreme_token}"},
        json={"display_name": "Admin Fondateur Modifié"},
    )
    assert self_edit.status_code == 200
    assert self_edit.json()["user"]["display_name"] == "Admin Fondateur Modifié"

    self_demote = client.put(
        "/api/v1/users/fondateur",
        headers={"Authorization": f"Bearer {supreme_token}"},
        json={"roles": ["technicien"]},
    )
    assert self_demote.status_code == 403
