"""Etape 1 « source unique des comptes » : Samba AD -> SSSD -> table ``users`` (RBAC).

Ces tests verifient les branches introduites par le login « LDAP d'abord +
repli bootstrap » :

* annuaire rejette  -> 401, **sans jamais retomber sur le mot de passe local**
  (c'est la propriete qui empeche de conserver deux magasins d'identifiants) ;
* annuaire valide mais aucune entree RBAC -> 403 ;
* annuaire configure mais injoignable -> 503 (echec ferme) ;
* annuaire non configure -> repli local (bootstrap / tests).
"""

import copy
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lyux-server-api" / "src"))

import admin_routes  # noqa: E402
import ldap_auth  # noqa: E402
import main as server_main  # noqa: E402
from database import Base, get_db  # noqa: E402
from orm_models import User  # noqa: E402
from security import hash_password  # noqa: E402

client = TestClient(server_main.app)

ADMIN = {"username": "lyux-admin", "password": "LyuxAdmin2026!"}


def _settings(uri="ldaps://server.lyux.lan", **kw):
    base = dict(
        uri=uri,
        base_dn="dc=lyux,dc=lan",
        search_base="ou=utilisateurs,dc=lyux,dc=lan",
        user_dn_template="uid={username},ou=utilisateurs,dc=lyux,dc=lan",
        bind_dn="",
        bind_password="",
        ca_cert="/non/existe/lyux-ca.crt",
        tls_validate="none",
        timeout=1.0,
    )
    base.update(kw)
    return ldap_auth.DirectorySettings(**base)


# ---------------------------------------------------------------------------
# Unitaires : ldap_auth.authenticate
# ---------------------------------------------------------------------------

def test_annuaire_non_configure_retourne_none():
    """Aucun URI -> repli local autorise (bootstrap, tests, pre-provisioning)."""
    assert ldap_auth.authenticate("alice", "secret", _settings(uri="")) is None


@pytest.mark.parametrize("username,password", [("", "x"), ("alice", ""), ("", "")])
def test_saisie_vide_rejete_sans_bind_anonyme(username, password):
    """Un mot de passe vide se traduirait en bind anonyme LDAP : rejet explicite."""
    assert ldap_auth.authenticate(username, password, _settings()) is False


def test_annuaire_valide_le_couple():
    cfg = _settings()
    search_conn = MagicMock()
    search_conn.search.return_value = True
    entry = MagicMock()
    entry.entry_dn = "uid=alice,ou=eleves,ou=utilisateurs,dc=lyux,dc=lan"
    search_conn.entries = [entry]

    bind_conn = MagicMock()
    bind_conn.bind.return_value = True

    with patch("ldap3.Server"), patch("ldap3.Tls"), patch(
        "ldap3.Connection", side_effect=[search_conn, bind_conn]
    ):
        assert ldap_auth.authenticate("alice", "good", cfg) is True
    bind_conn.bind.assert_called_once()


def test_annuaire_rejette_le_couple():
    cfg = _settings()
    search_conn = MagicMock()
    search_conn.search.return_value = True
    entry = MagicMock()
    entry.entry_dn = "uid=alice,ou=eleves,ou=utilisateurs,dc=lyux,dc=lan"
    search_conn.entries = [entry]

    bind_conn = MagicMock()
    bind_conn.bind.return_value = False

    with patch("ldap3.Server"), patch("ldap3.Tls"), patch(
        "ldap3.Connection", side_effect=[search_conn, bind_conn]
    ):
        assert ldap_auth.authenticate("alice", "bad", cfg) is False


def test_recherche_impossible_retombe_sur_le_gabarit_dn():
    """Recherche refusee (pas de compte de service) -> gabarit DN, puis bind."""
    from ldap3.core.exceptions import LDAPException

    cfg = _settings()
    search_conn = MagicMock()
    search_conn.search.side_effect = LDAPException("insufficient access")

    bind_conn = MagicMock()
    bind_conn.bind.return_value = False

    with patch("ldap3.Server"), patch("ldap3.Tls"), patch(
        "ldap3.Connection", side_effect=[search_conn, bind_conn]
    ) as mock_conn:
        assert ldap_auth.authenticate("alice", "bad", cfg) is False

    # 2e construction de Connection = le bind, avec le DN issu du gabarit.
    bind_kwargs = mock_conn.call_args_list[1].kwargs
    assert bind_kwargs["user"] == "uid=alice,ou=utilisateurs,dc=lyux,dc=lan"


def test_annuaire_injoignable_echec_ferme():
    """Configure mais injoignable -> DirectoryUnavailable (jamais de repli local)."""
    from ldap3.core.exceptions import LDAPSocketOpenError

    cfg = _settings()
    search_conn = MagicMock()
    search_conn.search.side_effect = LDAPSocketOpenError("connection refused")
    bind_conn = MagicMock()
    bind_conn.bind.side_effect = LDAPSocketOpenError("connection refused")

    with patch("ldap3.Server"), patch("ldap3.Tls"), patch(
        "ldap3.Connection", side_effect=[search_conn, bind_conn]
    ):
        with pytest.raises(ldap_auth.DirectoryUnavailable):
            ldap_auth.authenticate("alice", "whatever", cfg)


def test_configuration_lue_dans_lenvironnement(monkeypatch):
    monkeypatch.setenv("LYUX_LDAP_URI", "ldaps://dc.lyux.lan")
    monkeypatch.setenv("LYUX_LDAP_BASE", "dc=lyux,dc=lan")
    cfg = ldap_auth.load_directory_settings()
    assert cfg.enabled is True
    assert cfg.uri == "ldaps://dc.lyux.lan"
    assert cfg.search_base == "ou=utilisateurs,dc=lyux,dc=lan"
    assert "{username}" in cfg.user_dn_template


def test_ca_absant_echec_ferme_en_mode_require():
    cfg = _settings(tls_validate="require", ca_cert="/non/existe/lyux-ca.crt")
    with pytest.raises(ldap_auth.DirectoryUnavailable):
        ldap_auth._build_tls(cfg)


# ---------------------------------------------------------------------------
# Endpoint : /api/v1/auth/login
# ---------------------------------------------------------------------------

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
    # Le limiteur de login est global a la session : on l'isole pour que ces
    # tests n'accumulent pas d'echecs sur les autres fichiers de test.
    monkeypatch.setattr(
        admin_routes,
        "LOGIN_RATE_LIMITER",
        admin_routes._RateLimiter(max_attempts=8, window_seconds=60, lock_seconds=120),
    )
    server_main.app.dependency_overrides[get_db] = override_get_db
    try:
        yield
    finally:
        server_main.app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_annuaire_rejette_ne_tombe_jamais_sur_le_local(monkeypatch):
    """Le mot de passe local est correct, l'annuaire dit non -> 401.

    C'est la propriete qui empeche la table ``users`` de rester un deuxieme
    magasin d'identifiants.
    """
    monkeypatch.setattr(ldap_auth, "authenticate", lambda u, p, s=None: False)
    res = client.post("/api/v1/auth/login", json=ADMIN)
    assert res.status_code == 401


def test_annuaire_valide_mais_aucune_entree_rbac(monkeypatch):
    """Identifiant present dans l'annuaire mais absent de la table RBAC -> 403."""
    monkeypatch.setattr(ldap_auth, "authenticate", lambda u, p, s=None: True)
    res = client.post("/api/v1/auth/login", json={"username": "inconnu", "password": "x"})
    assert res.status_code == 403
    assert "RBAC" in res.json()["detail"]


def test_annuaire_valide_et_entree_rbac_ok(monkeypatch):
    monkeypatch.setattr(ldap_auth, "authenticate", lambda u, p, s=None: True)
    res = client.post("/api/v1/auth/login", json=ADMIN)
    assert res.status_code == 200
    assert "access_token" in res.json()


def test_annuaire_injoignable_renvoie_503(monkeypatch):
    """Echec ferme : pas de retour silencieux sur les mots de passe locaux."""
    def _boom(u, p, s=None):
        raise ldap_auth.DirectoryUnavailable("dc hors ligne")

    monkeypatch.setattr(ldap_auth, "authenticate", _boom)
    res = client.post("/api/v1/auth/login", json=ADMIN)
    assert res.status_code == 503


def test_annuaire_non_configure_repli_local(monkeypatch):
    """Bootstrap : sans annuaire, le compte local reste utilisable."""
    monkeypatch.setattr(ldap_auth, "authenticate", lambda u, p, s=None: None)
    res = client.post("/api/v1/auth/login", json=ADMIN)
    assert res.status_code == 200

    bad = client.post("/api/v1/auth/login", json={"username": "lyux-admin", "password": "nope"})
    assert bad.status_code == 401
