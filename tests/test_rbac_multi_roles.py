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
    monkeypatch.setattr(admin_routes, "SessionLocal", sessionmaker(autocommit=False, autoflush=False, bind=engine))
    with Session(engine) as session:
        session.add(User(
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
        session.commit()

    monkeypatch.setattr(admin_routes, "_STATE", copy.deepcopy(admin_routes._STATE))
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


def _login(username: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_default_roles_and_technicien_distinct_from_admin():
    tok = _login("lyux-admin", "LyuxAdmin2026!")
    res = client.get("/api/v1/roles", headers={"Authorization": f"Bearer {tok}"})
    assert res.status_code == 200
    data = res.json()
    assert data["schema"] == "lyux-rbac-matrix"
    assert data["schema_version"] == 1
    role_ids = [r["id"] for r in data["roles"]]
    for expected in ("admin", "technicien", "direction", "viesco", "enseignant", "eleve"):
        assert expected in role_ids


def test_multi_role_highest_priority_effective_role_and_cumulative_permissions():
    admin_tok = _login("lyux-admin", "LyuxAdmin2026!")
    # Création d'un compte avec deux rôles : enseignant (40) + technicien (85)
    create_res = client.post(
        "/api/v1/users/create",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "username": "j.multirole",
            "first_name": "Jean",
            "last_name": "Multirole",
            "role": "enseignant",
            "classe": "T-NSI",
        },
    )
    assert create_res.status_code == 200, create_res.text
    created_pwd = create_res.json()["user"]["password"]

    # Attribution des deux rôles via PUT /api/v1/users/{username}
    upd = client.put(
        "/api/v1/users/j.multirole",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"roles": ["enseignant", "technicien"]},
    )
    assert upd.status_code == 200, upd.text
    user_view = upd.json()["user"]
    assert user_view["effective_role"] == "technicien"
    assert set(user_view["roles"]) == {"enseignant", "technicien"}
    assert user_view["permissions"]["parc.manage"] is True
    assert user_view["permissions"]["parc.room_lock"] is True
    assert user_view["permissions"]["roles.manage"] is False

    # Vérification /auth/me avec le compte multi-rôles
    user_tok = _login("j.multirole", created_pwd)
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {user_tok}"})
    assert me.status_code == 200
    assert me.json()["effective_role"] == "technicien"
    assert me.json()["permissions"]["releases.manage"] is True
    assert me.json()["permissions"]["roles.manage"] is False

    # Un utilisateur sans roles.manage reçoit 403 sur POST /api/v1/roles
    forbidden = client.post(
        "/api/v1/roles",
        headers={"Authorization": f"Bearer {user_tok}"},
        json={"name": "Referent NSI", "priority": 45},
    )
    assert forbidden.status_code == 403


def test_custom_role_lifecycle_and_system_role_protection():
    admin_tok = _login("lyux-admin", "LyuxAdmin2026!")
    headers = {"Authorization": f"Bearer {admin_tok}"}

    # Un rôle système ne peut pas être supprimé
    del_sys = client.delete("/api/v1/roles/technicien", headers=headers)
    assert del_sys.status_code == 400

    # Création puis suppression d'un rôle personnalisé
    created = client.post(
        "/api/v1/roles",
        headers=headers,
        json={
            "id": "referent-labo",
            "name": "Référent Labo",
            "description": "Gestion des logiciels de sciences",
            "priority": 50,
            "permissions": {"dashboard.view": True, "apps.manage": True},
        },
    )
    assert created.status_code == 200, created.text
    assert created.json()["role"]["id"] == "referent-labo"

    deleted = client.delete("/api/v1/roles/referent-labo", headers=headers)
    assert deleted.status_code == 200


def test_admin_user_password_update_admin_login_and_user_deletion():
    admin_tok = _login("lyux-admin", "LyuxAdmin2026!")
    headers = {"Authorization": f"Bearer {admin_tok}"}

    c = client.post(
        "/api/v1/users/create",
        headers=headers,
        json={
            "username": "camille.rousseau",
            "first_name": "Camille",
            "last_name": "Rousseau",
            "role": "admin",
            "classe": "Direction",
            "password": "InitAdmin2026!",
        },
    )
    assert c.status_code == 200, c.text

    # Modification manuelle du mot de passe
    rst = client.post(
        "/api/v1/control/reset-password",
        headers=headers,
        json={"username": "camille.rousseau", "new_password": "NewAdmin2026!"},
    )
    assert rst.status_code == 200
    assert rst.json()["new_password"] == "NewAdmin2026!"

    # Le nouvel administrateur accède au panneau admin avec son nouveau mot de passe
    new_admin_tok = _login("camille.rousseau", "NewAdmin2026!")
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_admin_tok}"})
    assert me.status_code == 200
    assert me.json()["effective_role"] == "admin"
    assert me.json()["permissions"]["roles.manage"] is True

    # Suppression du compte
    d = client.delete("/api/v1/users/camille.rousseau", headers=headers)
    assert d.status_code == 200

