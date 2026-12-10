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
        user_dn_template="CN={username},ou=utilisateurs,dc=lyux,dc=lan",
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
    assert bind_kwargs["user"] == "CN=alice,ou=utilisateurs,dc=lyux,dc=lan"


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
    assert "{username}" in cfg.user_dn_template


def test_search_base_par_defaut_couvre_cn_users(monkeypatch):
    """Mesure AC5 sur Samba AD reel : le défaut doit couvrir CN=Users.

    Un compte cree par `samba-tool user create` atterrit dans
    CN=Users,DC=lyux,DC=lan (pas dans ou=utilisateurs), avec
    cn = NOM COMPLET et non le login. Une base par defaut cantonnee a
    ou=utilisateurs raterait ce compte -> 401 sur un compte valide.
    La racine du domaine, en scope SUBTREE, couvre les deux conventions.
    """
    monkeypatch.setenv("LYUX_LDAP_BASE", "DC=lyux,DC=lan")
    monkeypatch.delenv("LYUX_LDAP_SEARCH_BASE", raising=False)
    cfg = ldap_auth.load_directory_settings()
    assert cfg.search_base == "DC=lyux,DC=lan"
    assert "ou=utilisateurs" not in cfg.search_base


def test_search_base_explicite_respectee(monkeypatch):
    """Un admin qui cantonne la recherche garde la main."""
    monkeypatch.setenv("LYUX_LDAP_BASE", "dc=lyux,dc=lan")
    monkeypatch.setenv("LYUX_LDAP_SEARCH_BASE", "ou=utilisateurs,dc=lyux,dc=lan")
    cfg = ldap_auth.load_directory_settings()
    assert cfg.search_base == "ou=utilisateurs,dc=lyux,dc=lan"


def test_ca_absant_echec_ferme_en_mode_require():
    cfg = _settings(tls_validate="require", ca_cert="/non/existe/lyux-ca.crt")
    with pytest.raises(ldap_auth.DirectoryUnavailable):
        ldap_auth._build_tls(cfg)


# ---------------------------------------------------------------------------
# Regressions : la construction Server()/Tls() et la lecture de la config
# sont HORS du try/except qui convertit en DirectoryUnavailable.
#
# Ces tests n'utilisent PAS de patch sur ldap3.Server ni ldap3.Tls : c'est
# precisement parceque les tests initiaux les patchaient que ces defauts
# passaient inapercus.
# ---------------------------------------------------------------------------

def test_uri_malformee_echec_ferme_et_non_500():
    """LDAPInvalidServerError doit devenir 503, pas un 500 FastAPI."""
    from ldap3.core.exceptions import LDAPException

    cfg = _settings(uri="ldaps://[mauvais")
    with pytest.raises(ldap_auth.DirectoryUnavailable):
        ldap_auth.authenticate("alice", "pw", cfg)
    # DirectoryUnavailable est bien le type attendu par login() -> 503.
    assert issubclass(ldap_auth.DirectoryUnavailable, RuntimeError)
    assert not issubclass(ldap_auth.DirectoryUnavailable, LDAPException)


def test_port_hors_bornes_echec_ferme():
    """LDAPInvalidPortError (port > 65535) doit devenir 503."""
    cfg = _settings(uri="ldap://hote:99999")
    with pytest.raises(ldap_auth.DirectoryUnavailable):
        ldap_auth.authenticate("alice", "pw", cfg)


def test_timeout_non_numerique_echec_ferme():
    """LYUX_LDAP_TIMEOUT='cinq' ne doit pas laisser un ValueError -> 500."""
    import os

    os.environ["LYUX_LDAP_TIMEOUT"] = "cinq"
    try:
        with pytest.raises(ldap_auth.DirectoryUnavailable):
            ldap_auth.load_directory_settings()
    finally:
        del os.environ["LYUX_LDAP_TIMEOUT"]


def test_timeout_non_positif_echec_ferme():
    import os

    os.environ["LYUX_LDAP_TIMEOUT"] = "0"
    try:
        with pytest.raises(ldap_auth.DirectoryUnavailable):
            ldap_auth.load_directory_settings()
    finally:
        del os.environ["LYUX_LDAP_TIMEOUT"]


def test_timeout_par_defaut_sans_variable():
    import os

    os.environ.pop("LYUX_LDAP_TIMEOUT", None)
    assert ldap_auth.load_directory_settings().timeout == 5.0


def test_gabarit_dn_par_defaut_utilise_cn_et_non_uid():
    """Samba AD cree les comptes avec --use-username-as-cn (import-users-csv.py).

    Le DN reel est donc ``CN=alice,OU=Eleves,OU=Utilisateurs,DC=...``. Un
    gabarit ``uid={username}`` produisait un DN inexistant : la recherche
    echouant (pas de compte de service), le bind retombait sur ce DN et
    renvoyait 401 pour un compte pourtant valide.
    """
    import os

    for var in ("LYUX_LDAP_USER_DN_TEMPLATE", "LYUX_LDAP_SEARCH_BASE"):
        os.environ.pop(var, None)
    try:
        cfg = ldap_auth.load_directory_settings()
        assert cfg.user_dn_template.startswith("CN={username},")
        assert not cfg.user_dn_template.startswith("uid=")
    finally:
        pass


def test_gabarit_dn_surcharge_par_lenvironnement():
    import os

    os.environ["LYUX_LDAP_USER_DN_TEMPLATE"] = "CN={username},OU=Eleves,dc=lyux,dc=lan"
    try:
        cfg = ldap_auth.load_directory_settings()
        assert cfg.user_dn_template == "CN={username},OU=Eleves,dc=lyux,dc=lan"
    finally:
        del os.environ["LYUX_LDAP_USER_DN_TEMPLATE"]


def test_recherche_couverte_sur_tout_le_sous_arbre():
    """La recherche doit descendre dans OU=Eleves,OU=Utilisateurs...

    ldap3.search est en SUBTREE par defaut : on verifie qu'aucun scope
    n'a ete force en BASE, sinon les comptes des sous-OU seraient invisibles.
    """
    from unittest.mock import patch as _patch

    cfg = _settings()
    search_conn = MagicMock()
    search_conn.search.return_value = True
    search_conn.entries = []
    bind_conn = MagicMock()
    bind_conn.bind.return_value = False

    with _patch("ldap3.Server"), _patch("ldap3.Tls"), _patch(
        "ldap3.Connection", side_effect=[search_conn, bind_conn]
    ):
        ldap_auth.authenticate("alice", "pw", cfg)

    kwargs = search_conn.search.call_args.kwargs
    # Soit aucun scope force (defaut ldap3 = SUBTREE), soit SUBTREE explicite.
    assert kwargs.get("search_scope", "SUBTREE") == "SUBTREE"
    # Et la base de recherche est bien celle qui contient les sous-OU.
    assert search_conn.search.call_args.args[0] == cfg.search_base


def test_ca_corrompu_echec_ferme(tmp_path):
    """Un CA existe mais n'est pas un PEM -> echec ferme, jamais de repli local.

    Note : ``Tls()`` ne leve PAS a la construction pour un fichier corrompu
    (verifie experimentalement) : le fichier passe le test d'existence et
    l'echec n'arrive qu'a la connexion. On simule donc cette connexion pour
    que le test soit deterministe et ne depende pas du reseau.
    """
    from ldap3.core.exceptions import LDAPSocketOpenError
    from unittest.mock import patch as _patch

    bad = tmp_path / "lyux-ca.crt"
    bad.write_text("CECI N EST PAS UN CERTIFICAT", encoding="utf-8")
    cfg = _settings(tls_validate="require", ca_cert=str(bad))

    # Le fichier existe -> _build_tls n'intercepte pas, on va jusqu'au reseau.
    assert ldap_auth._build_tls(cfg) is not None

    # Un echec de recherche n'est PAS fatal (retombee prevue sur le gabarit
    # DN) : c'est le bind qui doit echouer fermement.
    conn = MagicMock()
    conn.search.side_effect = LDAPSocketOpenError("echec TLS")
    conn.bind.side_effect = LDAPSocketOpenError("echec TLS")
    with _patch("ldap3.Server"), _patch("ldap3.Tls"), _patch(
        "ldap3.Connection", return_value=conn
    ):
        with pytest.raises(ldap_auth.DirectoryUnavailable):
            ldap_auth.authenticate("alice", "pw", cfg)
    # 2 connexions sharing the same mock (recherche + bind) -> 2 unbinds,
    # un par connection : aucune ne doit rester ouverte.
    assert conn.unbind.call_count == 2


def test_identifiant_upn_complet_est_recherche():
    """alice@lyux.lan doit chercher un userPrincipalName EGALE, sans joker.

    Defaut d'origine : le filtre produisait
    ``userPrincipalName=alice@lyux.lan@*`` et ne matchait jamais -> le
    compte etait introuvable, donc 401 pour un compte pourtant valide.
    """
    from unittest.mock import patch as _patch

    cfg = _settings()
    search_conn = MagicMock()
    search_conn.search.return_value = True
    search_conn.entries = []
    bind_conn = MagicMock()
    bind_conn.bind.return_value = False

    with _patch("ldap3.Server"), _patch("ldap3.Tls"), _patch(
        "ldap3.Connection", side_effect=[search_conn, bind_conn]
    ):
        ldap_auth.authenticate("alice@lyux.lan", "pw", cfg)

    search_filter = search_conn.search.call_args.args[1]
    assert "(userPrincipalName=alice@lyux.lan)" in search_filter
    assert "alice@lyux.lan@*" not in search_filter


def test_identifiant_court_complete_par_le_domaine():
    """Sans '@', on garde le joker pour completer alice -> alice@lyux.lan."""
    from unittest.mock import patch as _patch

    cfg = _settings()
    search_conn = MagicMock()
    search_conn.search.return_value = True
    search_conn.entries = []
    bind_conn = MagicMock()
    bind_conn.bind.return_value = False

    with _patch("ldap3.Server"), _patch("ldap3.Tls"), _patch(
        "ldap3.Connection", side_effect=[search_conn, bind_conn]
    ):
        ldap_auth.authenticate("alice", "pw", cfg)

    search_filter = search_conn.search.call_args.args[1]
    assert "(userPrincipalName=alice@*)" in search_filter


def test_recherche_et_bind_libere_la_connection():
    """unbind() doit etre appele meme si bind() leve (socket coupee)."""
    from ldap3.core.exceptions import LDAPSocketOpenError
    from unittest.mock import patch as _patch

    cfg = _settings()
    search_conn = MagicMock()
    search_conn.search.return_value = True
    entry = MagicMock()
    entry.entry_dn = "uid=alice,ou=eleves,dc=lyux,dc=lan"
    search_conn.entries = [entry]

    bind_conn = MagicMock()
    bind_conn.bind.side_effect = LDAPSocketOpenError("socket coupee")

    with _patch("ldap3.Server"), _patch("ldap3.Tls"), _patch(
        "ldap3.Connection", side_effect=[search_conn, bind_conn]
    ):
        with pytest.raises(ldap_auth.DirectoryUnavailable):
            ldap_auth.authenticate("alice", "pw", cfg)

    bind_conn.unbind.assert_called_once()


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
