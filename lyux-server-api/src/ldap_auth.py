"""Authentification aupres de l'annuaire Samba AD — source unique des identifiants.

Flux cible (etape 1 « source unique des comptes ») ::

    Samba AD ──► SSSD (postes)  ──► login systeme
             ──► API /auth/login ──► table ``users`` (RBAC)

La table ``users`` ne porte plus l'identite : elle porte le *role*. Trois
retours possibles pour :func:`authenticate` :

``None``
    Annuaire non configure -> repli local autorise (bootstrap, environnement
    de test, tout premier demarrage avant provisionnement du domaine).

``True`` / ``False``
    L'annuaire a tranche. **Un rejet de l'annuaire ne retombe jamais sur le
    mot de passe local** : ce serait maintenir deux magasins d'identifiants.

:raises:`DirectoryUnavailable`
    Annuaire configure mais injoignable -> echec *ferme* (HTTP 503), jamais
    d'ouverture de secours sur les mots de passe locaux.

Configuration (variables d'environnement) :

========================  ====================================================
``LYUX_LDAP_URI``         URI LDAP(S), ex. ``ldaps://server.lyux.lan``.
                          Vide = annuaire desactive (repli local).
``LYUX_LDAP_BASE``        DN de base, defaut ``dc=lyux,dc=lan``.
``LYUX_LDAP_SEARCH_BASE`` Base de recherche users,
                          defaut ``ou=utilisateurs,<LYUX_LDAP_BASE>``.
``LYUX_LDAP_BIND_DN``     Compte de service pour la recherche (optionnel).
``LYUX_LDAP_BIND_PASSWORD`` Mot de passe du compte de service.
``LYUX_LDAP_USER_DN_TEMPLATE`` Gabarit DN si la recherche echoue, defaut
                          ``CN={username},<LYUX_LDAP_SEARCH_BASE>``
                          (Samba AD cree les comptes avec
                          ``--use-username-as-cn`` : le RDN est ``CN=``).
``LYUX_LDAP_CA_CERT``     Certificat CA du domaine.
``LYUX_LDAP_TLS_VALIDATE````require`` (defaut) ou ``none`` (lab seulement).
``LYUX_LDAP_TIMEOUT``     Timeout secondes, defaut ``5``.
========================  ====================================================

.. note::
   Ce module n'a pas ete exerce contre un annuaire Samba AD reel : il est
   inactif tant que ``LYUX_LDAP_URI`` est vide, donc sans effet sur les
   environnements existants. A valider sur le laboratoire avant activation.
"""

from __future__ import annotations

import logging
import os
import ssl
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger("lyux.api")


class DirectoryUnavailable(RuntimeError):
    """Annuaire configure mais injoignable : echec ferme, pas de repli local."""


@dataclass(frozen=True)
class DirectorySettings:
    uri: str
    base_dn: str
    search_base: str
    user_dn_template: str
    bind_dn: str
    bind_password: str
    ca_cert: str
    tls_validate: str
    timeout: float

    @property
    def enabled(self) -> bool:
        """L'annuaire est la source d'identites seulement s'il est configure."""
        return bool(self.uri)


def load_directory_settings() -> DirectorySettings:
    """Lit la configuration annuaire depuis l'environnement."""
    base_dn = os.getenv("LYUX_LDAP_BASE", "dc=lyux,dc=lan").strip()
    # Base de recherche par defaut = racine du domaine, pas ou=utilisateurs.
    # Mesure AC5 sur une instance Samba AD reelle : un compte cree par
    # `samba-tool user create` atterrit dans CN=Users, pas dans
    # ou=utilisateurs, et son cn vaut le NOM COMPLET ("Alice Test") alors
    # que l'import CSV place cn=<login> dans ou=utilisateurs. Chercher trop
    # bas fait rater des comptes valides -> 401. Le scope SUBTREE depuis la
    # racine couvre CN=Users et toutes les OU d'un coup.
    search_base = os.getenv("LYUX_LDAP_SEARCH_BASE", base_dn).strip()
    return DirectorySettings(
        uri=os.getenv("LYUX_LDAP_URI", "").strip(),
        base_dn=base_dn,
        search_base=search_base,
        user_dn_template=os.getenv(
            # Repli, jamais la voie normale : en AD le cn n'est PAS
            # sAMAccountName (mesure AC5 : sAMAccountName=alice.test a pour
            # DN "CN=Alice Test,CN=Users,..."), donc ce gabarit n'est exact
            # que pour les comptes issus de l'import CSV
            # (cn=<login>, --use-username-as-cn). D'ou l'ordre : la
            # recherche d'abord, le gabarit seulement en secours.
            "LYUX_LDAP_USER_DN_TEMPLATE", "CN={username}," + search_base
        ).strip(),
        bind_dn=os.getenv("LYUX_LDAP_BIND_DN", "").strip(),
        bind_password=os.getenv("LYUX_LDAP_BIND_PASSWORD", ""),
        ca_cert=os.getenv(
            "LYUX_LDAP_CA_CERT", "/usr/local/share/ca-certificates/lyux/lyux-ca.crt"
        ).strip(),
        tls_validate=os.getenv("LYUX_LDAP_TLS_VALIDATE", "require").strip().lower(),
        timeout=_parse_timeout(os.getenv("LYUX_LDAP_TIMEOUT")),
    )


def _parse_timeout(raw: Optional[str]) -> float:
    """Convertit ``LYUX_LDAP_TIMEOUT`` — une valeur invalide est un echec ferme.

    Une exception ``ValueError`` laitee ici remonterait telle quelle jusqu'a
    FastAPI et produirait un 500 au lieu d'un 503.
    """
    value = (raw or "").strip() or "5"
    try:
        timeout = float(value)
    except ValueError as exc:
        raise DirectoryUnavailable(
            f"LYUX_LDAP_TIMEOUT invalide : {value!r} (un nombre de secondes attendu)."
        ) from exc
    if timeout <= 0:
        raise DirectoryUnavailable(
            f"LYUX_LDAP_TIMEOUT invalide : {value!r} (doit etre > 0)."
        )
    return timeout


def authenticate(
    username: str, password: str, settings: Optional[DirectorySettings] = None
) -> Optional[bool]:
    """Verifie un couple identifiant/mot de passe aupres de Samba AD.

    Returns:
        ``True``  : l'annuaire a valide le couple.
        ``False`` : l'annuaire a rejete le couple (ou saisie invalide).
        ``None``  : annuaire non configure -> repli local autorise.

    Raises:
        DirectoryUnavailable: annuaire configure mais inaccessible, ou
            ``ldap3`` absent alors que l'annuaire est requis.
    """
    cfg = settings if settings is not None else load_directory_settings()
    if not cfg.enabled:
        return None
    # Un mot de passe vide se traduit en bind anonyme chez LDAP : a rejeter
    # explicitement plutot que de laisser l'annuaire trancher.
    if not username or not password:
        return False

    try:
        from ldap3 import ALL, Connection, Server, Tls
        from ldap3.core.exceptions import LDAPException, LDAPSocketOpenError
    except ImportError as exc:  # pragma: no cover - dependance manquante
        raise DirectoryUnavailable(
            "LYUX_LDAP_URI est configure mais la bibliotheque 'ldap3' est absente "
            "du conteneur lyux-api."
        ) from exc

    # _build_tls() et Server() lèvent des LDAPException (URI malformée, port
    # hors bornes, CA corrompu) : elles doivent devenir un 503, pas un 500.
    try:
        tls = _build_tls(cfg)
        server = Server(
            cfg.uri,
            use_ssl=cfg.uri.lower().startswith("ldaps"),
            tls=tls,
            connect_timeout=cfg.timeout,
            get_info=ALL,
        )
    except LDAPException as exc:
        raise DirectoryUnavailable(f"Configuration LDAP invalide : {exc}") from exc
    except OSError as exc:
        raise DirectoryUnavailable(f"Configuration LDAP invalide : {exc}") from exc

    try:
        dn = _locate_dn(server, username, cfg)
    except LDAPSocketOpenError as exc:
        raise DirectoryUnavailable(f"Annuaire LDAP injoignable : {exc}") from exc
    except LDAPException as exc:
        raise DirectoryUnavailable(f"Impossible de localiser le compte : {exc}") from exc

    try:
        conn = Connection(
            server,
            user=dn,
            password=password,
            auto_bind=False,
            receive_timeout=cfg.timeout,
            raise_exceptions=False,
        )
        try:
            ok = bool(conn.bind())
        finally:
            # Toujours liberer : bind() peut lever (socket coupee) et laisser
            # la connexion ouverte.
            conn.unbind()
        return ok
    except LDAPSocketOpenError as exc:
        raise DirectoryUnavailable(f"Annuaire LDAP injoignable : {exc}") from exc
    except LDAPException as exc:
        raise DirectoryUnavailable(f"Echec du bind LDAP : {exc}") from exc


def _build_tls(cfg: DirectorySettings):
    """Construit le contexte TLS : validation stricte par defaut (echec ferme)."""
    from ldap3 import Tls

    if cfg.tls_validate == "none":
        logger.warning(
            "LYUX_LDAP_TLS_VALIDATE=none : la validation du certificat LDAP est "
            "desactivee (usage lab uniquement)."
        )
        return Tls(validate=ssl.CERT_NONE, version=ssl.PROTOCOL_TLS_CLIENT)

    if not cfg.ca_cert or not os.path.exists(cfg.ca_cert):
        raise DirectoryUnavailable(
            f"Certificat CA LDAP introuvable : {cfg.ca_cert!r}. Corriger "
            "LYUX_LDAP_CA_CERT ou definir LYUX_LDAP_TLS_VALIDATE=none en lab."
        )
    return Tls(
        validate=ssl.CERT_REQUIRED,
        ca_certs_file=cfg.ca_cert,
        version=ssl.PROTOCOL_TLS_CLIENT,
    )


def _locate_dn(server, username: str, cfg: DirectorySettings) -> str:
    """Retourne le DN du compte.

    1. Recherche dans ``LYUX_LDAP_SEARCH_BASE`` (compte de service si fourni,
       sinon anonyme) — couvre les sous-OU ``ou=eleves``, ``ou=enseignants``…
    2. A defaut, gabarit DN ``LYUX_LDAP_USER_DN_TEMPLATE``.
    """
    from ldap3 import Connection
    from ldap3.core.exceptions import LDAPException, LDAPSocketOpenError
    from ldap3.utils.conv import escape_filter_chars
    from ldap3.utils.dn import escape_rdn

    escaped = escape_filter_chars(username)
    # Trois formes d'identifiant acceptees :
    #   * uid / sAMAccountName  -> recherche classique ;
    #   * userPrincipalName exact -> l'utilisateur tape son UPN complet
    #     (alice@lyux.lan) : une egalite, jamais un joker, sinon le filtre
    #     deviendrait userPrincipalName=alice@lyux.lan@* et ne matcherait rien.
    #   * userPrincipalName avec joker -> il tape le court (alice) et on
    #     complete par le domaine.
    if "@" in escaped:
        upn_clause = f"(userPrincipalName={escaped})"
    else:
        upn_clause = f"(userPrincipalName={escaped}@*)"
    search_filter = (
        f"(|(uid={escaped})(sAMAccountName={escaped}){upn_clause})"
    )

    try:
        conn = Connection(
            server,
            user=cfg.bind_dn or None,
            password=cfg.bind_password or None,
            auto_bind=True,
            receive_timeout=cfg.timeout,
            raise_exceptions=False,
        )
        try:
            if conn.search(cfg.search_base, search_filter, attributes=["dn"], size_limit=1):
                if conn.entries:
                    return str(conn.entries[0].entry_dn)
        finally:
            conn.unbind()
    except (LDAPException, LDAPSocketOpenError):
        logger.warning(
            "Recherche LDAP impossible, passage au gabarit DN (%s) : ce "
            "gabarit suppose cn == sAMAccountName, ce qui est faux hors "
            "import CSV. Verifier LYUX_LDAP_SEARCH_BASE.",
            cfg.user_dn_template,
            exc_info=True,
        )

    return cfg.user_dn_template.format(username=escape_rdn(username))
