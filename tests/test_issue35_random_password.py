import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
API_SRC = REPO_ROOT / "lyux-server-api" / "src"
if str(API_SRC) not in sys.path:
    sys.path.insert(0, str(API_SRC))

os.environ.setdefault("LYUX_AUTH_SECRET", "test-secret-for-unit-tests-only-32chars-min")

from fastapi.testclient import TestClient


def test_create_user_and_csv_import_generate_unique_random_passwords(monkeypatch):
    import admin_routes
    import main as main_mod
    from database import Base, SessionLocal, engine
    from orm_models import User
    from security import hash_password

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(User).filter(User.username == "lyux-admin").first() is None:
            db.add(User(
                username="lyux-admin",
                display_name="Admin",
                role="admin",
                roles=["admin"],
                password_hash=hash_password("AdminSecretTest2026!"),
                status="active",
                is_active=True,
            ))
            db.commit()
    finally:
        db.close()

    client = TestClient(main_mod.app)
    tok = admin_routes._sign_token({
        "sub": "lyux-admin",
        "jti": "jti-issue35-admin",
        "iat": 9999999999,
        "exp": 9999999999,
    })
    headers = {"Authorization": f"Bearer {tok}"}

    r1 = client.post(
        "/api/v1/users/create",
        headers=headers,
        json={"username": "test.u1", "first_name": "Test", "last_name": "U1", "role": "eleve", "classe": "1G1"},
    )
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert len(d1["initial_password"]) >= 24
    assert d1["user"]["password"] == d1["initial_password"]

    r2 = client.post(
        "/api/v1/users/create",
        headers=headers,
        json={"username": "test.u2", "first_name": "Test", "last_name": "U2", "role": "eleve", "classe": "1G1"},
    )
    assert r2.status_code == 200, r2.text
    assert r2.json()["initial_password"] != d1["initial_password"]

    # GET /api/v1/users ne doit jamais exposer de mot de passe en clair
    list_res = client.get("/api/v1/users", headers=headers)
    assert list_res.status_code == 200
    for u in list_res.json():
        assert "password" not in u
        assert "initial_password" not in u

    # Import CSV : mots de passe aléatoires distincts
    csv_res = client.post(
        "/api/v1/users/import-csv",
        headers=headers,
        json={"csv_content": "nom,prenom,role,classe\nAlpha,Jean,eleve,1G1\nBeta,Luc,eleve,1G1", "dry_run": True},
    )
    assert csv_res.status_code == 200, csv_res.text
    imported = csv_res.json()["imported"]
    assert len(imported) == 2
    assert len(imported[0]["password"]) >= 20
    # Import CSV Pronote/SIECLE (point-virgule + accents + en-têtes variés)
    csv_pronote = client.post(
        "/api/v1/users/import-csv",
        headers=headers,
        json={"csv_content": "\ufeffNom;Prénom;Profil;Division\nÉléve;Chloé;Élève;2nde2\nProf;Rémi;Enseignant;1G1", "dry_run": True},
    )
    assert csv_pronote.status_code == 200, csv_pronote.text
    p_imp = csv_pronote.json()["imported"]
    assert len(p_imp) == 2
    assert p_imp[0]["username"] == "chloe.eleve"
    assert p_imp[0]["classe"] == "2NDE2"
    assert p_imp[1]["role"] == "enseignant"
    assert len(p_imp[0]["initial_password"]) >= 16
