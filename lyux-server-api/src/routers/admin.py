import base64
import datetime
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import socket
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

try:
    from . import crud
    from .database import SessionLocal, get_db
    from .orm_models import Setup, User
    from .security import hash_password, verify_password
except ImportError:
    import crud
    from database import SessionLocal, get_db
    from orm_models import Setup, User
    from security import hash_password, verify_password

import ldap_auth
from rbac import (
    DEFAULT_PERMISSION_MATRIX,
    DEFAULT_ROLES,
    RBAC_SCHEMA,
    RBAC_SCHEMA_VERSION,
    SYSTEM_ROLE_IDS,
    build_user_rbac_view,
    ensure_rbac_state,
    normalize_role_id,
    normalize_user_roles,
)
from profiles import (
    APPROVED_PACKAGES,
    APPROVED_THEMES,
    APPROVED_THEME_IDS,
    APPROVED_THEME_IDS_BY_KIND,
    DEFAULT_KDE_ACCESS,
    DEFAULT_KIOSK_RESTRICTIONS,
    DEFAULT_LOGIN_THEMES,
    DEFAULT_PROFILES,
    RESOLUTION_LAYERS,
    ensure_desktop_policy,
    ensure_profiles_state,
    ensure_themes_catalog,
    record_profile_audit,
    resolve_effective_profile,
)
from sessions import (
    check_and_register_session,
    check_and_register_session_db,
    get_session_state_db,
    register_logout,
    register_logout_db,
    stable_uid_for_username,
)
from ssh_ca import exec_ssh_batch, get_ssh_ca_public_key

router = APIRouter(prefix="/api/v1", tags=["admin-ui"])

def _load_auth_secret() -> bytes:
    """Charge LYUX_AUTH_SECRET en fail-fast (aucun secret par défaut toléré)."""
    raw = (os.getenv("LYUX_AUTH_SECRET") or "").strip()
    if not raw or raw == "lyux-dev-secret-change-in-production" or len(raw) < 16:
        raise RuntimeError(
            "LYUX_AUTH_SECRET manquant, faible (<16 caractères) ou égal à la valeur par défaut."
        )
    return raw.encode("utf-8")


AUTH_SECRET = _load_auth_secret()
TOKEN_TTL_SECONDS = int(os.getenv("LYUX_TOKEN_TTL", str(12 * 3600)))

# Persistance légère sur le volume /app/data (ou ./data en local)
DATA_DIR = Path(os.getenv("LYUX_DATA_DIR", "/app/data" if Path("/app/data").exists() else str(Path(__file__).resolve().parent.parent / "data")))
STATE_FILE = DATA_DIR / "admin_state.json"

DEFAULT_ROLES = [
    {"id": "admin", "name": "Administrateur", "description": "Accès complet au serveur et aux outils système"},
    {"id": "direction", "name": "Direction", "description": "Pilotage pédagogique et rapports consolidés"},
    {"id": "enseignant", "name": "Enseignant", "description": "Classes, partages pédagogiques et logiciels"},
    {"id": "viesco", "name": "Vie scolaire", "description": "Suivi des élèves et des inscriptions"},
    {"id": "eleve", "name": "Élève", "description": "Poste personnel et ressources de sa classe"},
]

DEFAULT_PERMISSION_MATRIX = [
    {"feature": "Tableau de bord", "admin": True, "direction": True, "enseignant": True, "viesco": True, "eleve": False},
    {"feature": "Parc & salles", "admin": True, "direction": False, "enseignant": False, "viesco": False, "eleve": False},
    {"feature": "Pilotage des mises à jour", "admin": True, "direction": False, "enseignant": False, "viesco": False, "eleve": False},
    {"feature": "Utilisateurs & classes", "admin": True, "direction": True, "enseignant": True, "viesco": True, "eleve": False},
    {"feature": "Logiciels", "admin": True, "direction": True, "enseignant": True, "viesco": False, "eleve": False},
    {"feature": "Versions OS & dépôt", "admin": True, "direction": False, "enseignant": False, "viesco": False, "eleve": False},
    {"feature": "Rôles & permissions", "admin": True, "direction": False, "enseignant": False, "viesco": False, "eleve": False},
    {"feature": "Intégrations", "admin": True, "direction": False, "enseignant": False, "viesco": False, "eleve": False},
    {"feature": "Configuration établissement", "admin": True, "direction": True, "enseignant": False, "viesco": False, "eleve": False},
]

DEFAULT_RELEASES = [
    {
        "id": "rel-1.0.0",
        "version": "1.0.0",
        "build": "20261122",
        "channel": "stable",
        "state": "published",
        "signature": "Vérifiée",
        "released_at": "2026-11-22",
        "size": "1.42 Go",
        "notes": "Version socle Debian 13 Trixie + KDE X11 + OOBE multi-établissements.",
        "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    },
    {
        "id": "rel-0.9.8",
        "version": "0.9.8",
        "build": "20261015",
        "channel": "archive",
        "state": "archived",
        "signature": "Vérifiée",
        "released_at": "2026-10-15",
        "size": "1.38 Go",
        "notes": "Ancienne image de test salle C14.",
        "sha256": "8f434346648f6b96df89dda901c5176b10a6d83961dd3c1ac88b59b2dc327aa4",
    },
]

DEFAULT_RELEASE_POLICY = {
    "channel": "stable",
    "auto_update": True,
    "update_window": "22:00 – 05:00",
    "require_signed": True,
    "canary_room": "C14",
}

def _is_fresh_install() -> bool:
    return os.getenv("LYUX_FRESH_INSTALL", "").strip().lower() in ("1", "true", "yes", "on")


def _detect_server_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("1.1.1.1", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return "192.168.10.1"


def _build_default_setup() -> Dict[str, Any]:
    fresh = _is_fresh_install()
    detected_ip = _detect_server_ip() if fresh else "192.168.10.1"
    return {
        "configured": False,
        "school_name": "" if fresh else "Lycée Opération Manchot",
        "uai_code": "",
        "academy": "",
        "school_year": "2026 – 2027",
        "domain": "lyux.lan",
        "admin_email": "" if fresh else "administration@lyux.lan",
        "timezone": "Europe/Paris",
        "network": {
            "server_ip": detected_ip,
            "subnet": "192.168.10.0/24",
            "gateway": "192.168.10.254",
            "dns": detected_ip,
        },
        "modules": {
            "samba_ad": True,
            "glpi": True,
            "uptime_kuma": True,
            "apt_cache": True,
            "veyon": True,
            "sso": False,
        },
        "enrollment_enabled": True,
        "auto_update": True,
        "update_window": "22:00 – 05:00",
        "default_profiles": ["standard", "nsi", "sciences", "multimedia"],
        "updated_at": None,
    }


DEFAULT_SETUP = _build_default_setup()


def _load_state() -> Dict[str, Any]:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception as exc:
            logging.getLogger("lyux.api").warning("Échec lecture admin_state (%s) : %s", STATE_FILE, exc)
    return {
        "setup": _build_default_setup(),
        "roles": list(DEFAULT_ROLES),
        "permission_matrix": list(DEFAULT_PERMISSION_MATRIX),
        "releases": list(DEFAULT_RELEASES),
        "release_policy": dict(DEFAULT_RELEASE_POLICY),
    }


def _save_state(state: Dict[str, Any]) -> None:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as exc:
        # En test ou lecture seule, on garde l'état en mémoire sans bloquer
        logging.getLogger("lyux.api").warning("Échec écriture admin_state (%s) : %s", STATE_FILE, exc)


_STATE = _load_state()
ensure_rbac_state(_STATE)
ensure_profiles_state(_STATE)
ensure_desktop_policy(_STATE)
ensure_themes_catalog(_STATE)


def _setup_to_dict(setup: Setup) -> Dict[str, Any]:
    return {
        "configured": setup.configured,
        "school_name": setup.school_name,
        "uai_code": setup.uai_code,
        "academy": setup.academy,
        "school_year": setup.school_year,
        "domain": setup.domain,
        "admin_email": setup.admin_email,
        "timezone": setup.timezone,
        "network": setup.network,
        "modules": setup.modules,
        "enrollment_enabled": setup.enrollment_enabled,
        "auto_update": setup.auto_update,
        "update_window": setup.update_window,
        "default_profiles": setup.default_profiles,
        "updated_at": setup.updated_at.isoformat() if setup.updated_at else None,
    }


def _user_to_dict(user: User) -> Dict[str, Any]:
    return {
        "username": user.username,
        "display_name": user.display_name,
        "email": user.email,
        "role": user.role,
        "roles": user.roles,
        "classe": user.classe,
        "subgroup": user.subgroup,
        "groups": user.groups,
        "room": user.room,
        "status": user.status,
        "is_active": user.is_active,
        "is_supreme": user.is_supreme,
    }


def _find_user(username: str, db: Session) -> Optional[Dict[str, Any]]:
    user = crud.get_user(db, (username or "").strip().lower())
    return _user_to_dict(user) if user is not None else None


def _get_registry():
    import state as state_mod
    return state_mod.RELEASE_REGISTRY


def _require_auth(authorization: Optional[str]) -> Dict[str, Any]:
    token = _extract_bearer(authorization)
    payload = _verify_token(token) if token else None
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session invalide ou expirée.",
        )
    roles_catalog, matrix = ensure_rbac_state(_STATE)
    db = SessionLocal()
    try:
        record = crud.get_user(db, payload.get("sub", ""))
        if record is None or record.status == "disabled" or not record.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Compte inconnu ou désactivé.",
            )
        return build_user_rbac_view(_user_to_dict(record), roles_catalog, matrix)
    finally:
        db.close()


def _require_permission(authorization: Optional[str], permission_key: str) -> Dict[str, Any]:
    user_view = _require_auth(authorization)
    if not user_view.get("permissions", {}).get(permission_key, False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Permission requise : {permission_key}",
        )
    return user_view


def _require_admin(authorization: Optional[str]) -> str:
    user_view = _require_auth(authorization)
    if user_view.get("effective_role") not in ("admin", "technicien"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Authentification administrateur ou technicien requise.",
        )
    return user_view["username"]


def _sign_token(payload: Dict[str, Any]) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(AUTH_SECRET, b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


_TOKEN_REVOCATION_LOCK = threading.Lock()
_REVOKED_JTIS: set[str] = set()
_USER_TOKEN_MIN_IAT: Dict[str, float] = {}


class _RateLimiter:
    """Limiteur de débit en mémoire par clé (IP, identifiant) avec verrouillage temporaire."""

    def __init__(self, max_attempts: int = 8, window_seconds: int = 60, lock_seconds: int = 120) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.lock_seconds = lock_seconds
        self._lock = threading.Lock()
        self._attempts: Dict[str, List[float]] = {}
        self._locked_until: Dict[str, float] = {}

    def _prune(self, key: str, now: float) -> List[float]:
        cutoff = now - self.window_seconds
        entries = [t for t in self._attempts.get(key, []) if t >= cutoff]
        self._attempts[key] = entries
        return entries

    def check_allowed(self, ip: str, subject: str = "") -> None:
        key = f"{ip or 'unknown'}:{(subject or '').strip().lower()}"
        now = time.monotonic()
        with self._lock:
            until = self._locked_until.get(key, 0.0)
            if now < until:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Trop de tentatives. Réessayez plus tard.",
                )

    def record_failure(self, ip: str, subject: str = "") -> None:
        key = f"{ip or 'unknown'}:{(subject or '').strip().lower()}"
        now = time.monotonic()
        with self._lock:
            entries = self._prune(key, now)
            entries.append(now)
            if len(entries) >= self.max_attempts:
                self._locked_until[key] = now + self.lock_seconds

    def reset(self, ip: str, subject: str = "") -> None:
        key = f"{ip or 'unknown'}:{(subject or '').strip().lower()}"
        with self._lock:
            self._attempts.pop(key, None)
            self._locked_until.pop(key, None)


LOGIN_RATE_LIMITER = _RateLimiter(max_attempts=8, window_seconds=60, lock_seconds=120)


def revoke_user_tokens(username: str) -> None:
    uname = (username or "").strip().lower()
    if not uname:
        return
    with _TOKEN_REVOCATION_LOCK:
        _USER_TOKEN_MIN_IAT[uname] = time.time()


def _verify_token(token: str) -> Optional[Dict[str, Any]]:
    if not token or "." not in token:
        return None
    try:
        b64, sig = token.split(".", 1)
        expected = hmac.new(AUTH_SECRET, b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        padded = b64 + "=" * (-len(b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        if payload.get("exp", 0) < time.time():
            return None
        sub = str(payload.get("sub") or "").strip().lower()
        jti = str(payload.get("jti") or "")
        iat = float(payload.get("iat", 0))
        with _TOKEN_REVOCATION_LOCK:
            if jti and jti in _REVOKED_JTIS:
                return None
            if sub and iat < _USER_TOKEN_MIN_IAT.get(sub, 0.0):
                return None
        return payload
    except Exception:
        return None


def _get_main_module():
    import state as state_mod
    return state_mod


def _extract_bearer(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


class LoginRequest(BaseModel):
    username: str
    password: str


class SetupBuildingInput(BaseModel):
    id: str
    name: str
    description: Optional[str] = ""


class SetupRoomInput(BaseModel):
    id: str
    building_id: str
    profile: str = "standard"
    capacity: int = 24
    teacher: Optional[str] = ""


class SetupPayload(BaseModel):
    school_name: str
    uai_code: Optional[str] = ""
    academy: Optional[str] = ""
    school_year: str = "2026 – 2027"
    domain: str = "lyux.lan"
    admin_email: str = "administration@lyux.lan"
    timezone: str = "Europe/Paris"
    network: Optional[Dict[str, str]] = None
    modules: Optional[Dict[str, bool]] = None
    enrollment_enabled: bool = True
    auto_update: bool = True
    update_window: str = "22:00 – 05:00"
    default_profiles: Optional[List[str]] = None
    buildings: Optional[List[SetupBuildingInput]] = None
    rooms: Optional[List[SetupRoomInput]] = None
    apply_topology: bool = False


class PermissionUpdatePayload(BaseModel):
    matrix: List[Dict[str, Any]]


class ReleaseCreatePayload(BaseModel):
    version: str
    profile_id: str = "standard"
    channel: str = "stable"
    family: str = "client"
    notes: str = ""
    size: str = "1.40 Go"
    artifacts: Optional[List[Dict[str, Any]]] = None


class ReleaseRevokePayload(BaseModel):
    reason: str = ""


class WakeRequest(BaseModel):
    hostname: str
    mac: Optional[str] = None


class RoleCreatePayload(BaseModel):
    id: Optional[str] = None
    name: str
    description: str = ""
    priority: int = 30
    permissions: Optional[Dict[str, bool]] = None


class UserUpdatePayload(BaseModel):
    display_name: Optional[str] = None
    role: Optional[str] = None
    roles: Optional[List[str]] = None
    classe: Optional[str] = None
    groups: Optional[List[str]] = None
    status: Optional[str] = None


# ------------------------------------------------------------------------------
# Bootstrap / Initialisation First-Run (Administrateur Suprême)
# ------------------------------------------------------------------------------

class BootstrapSupremeAdminPayload(BaseModel):
    username: str
    display_name: str
    password: str
    email: Optional[str] = ""


def _has_supreme_admin(users: List[Dict[str, Any]]) -> bool:
    return any(bool(u.get("is_supreme")) or u.get("role") == "admin" for u in users)


@router.get("/bootstrap/status")
def bootstrap_status(db: Session = Depends(get_db)):
    setup_record = crud.get_setup(db)
    setup = _setup_to_dict(setup_record) if setup_record else _STATE.get("setup", DEFAULT_SETUP)
    return {
        "has_supreme_admin": any(user.is_supreme for user in crud.get_all_users(db)),
        "configured": bool(setup.get("configured", False)),
        "fresh_install": _is_fresh_install(),
        "detected_ip": _detect_server_ip(),
    }


@router.post("/bootstrap/supreme-admin")
def bootstrap_supreme_admin(req: BootstrapSupremeAdminPayload, db: Session = Depends(get_db)):
    if any(user.is_supreme for user in crud.get_all_users(db)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Un administrateur suprême existe déjà.",
        )

    username = (req.username or "").strip().lower()
    display_name = (req.display_name or "").strip()
    password = req.password or ""

    if not re.fullmatch(r"[a-z0-9._-]{3,32}", username):
        raise HTTPException(
            status_code=400,
            detail="Identifiant invalide (3 à 32 caractères : lettres, chiffres, '.', '_', '-').",
        )
    if not display_name:
        raise HTTPException(status_code=400, detail="Le nom complet est requis.")
    if len(password) < 8:
        raise HTTPException(
            status_code=400,
            detail="Le mot de passe doit contenir au moins 8 caractères.",
        )

    if crud.get_user(db, username):
        raise HTTPException(status_code=409, detail="Cet identifiant existe déjà.")
    user_record = crud.create_user(db, {
        "username": username,
        "display_name": display_name,
        "email": (req.email or "").strip(),
        "role": "admin",
        "roles": ["admin"],
        "classe": "Administration",
        "room": "ALL",
        "status": "active",
        "is_active": True,
        "is_supreme": True,
        "password_hash": hash_password(password),
    })
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    new_user = _user_to_dict(user_record)

    roles_catalog, matrix = ensure_rbac_state(_STATE)
    user_view = build_user_rbac_view(new_user, roles_catalog, matrix)
    now = time.time()
    token = _sign_token({
        "sub": new_user["username"],
        "role": user_view["effective_role"],
        "roles": user_view["roles"],
        "display_name": user_view["display_name"],
        "iat": now,
        "exp": int(now) + TOKEN_TTL_SECONDS,
    })
    return {
        "status": "created",
        "access_token": token,
        "token_type": "bearer",
        "expires_in": TOKEN_TTL_SECONDS,
        "user": user_view,
    }


# ------------------------------------------------------------------------------
# Authentification
# ------------------------------------------------------------------------------

@router.post("/auth/login")
def login(req: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """Authentifie un compte.

    Source unique des identifiants : **Samba AD** (via ``ldap_auth``) lorsque
    l'annuaire est configure. La table ``users`` ne porte que le RBAC — un
    rejet de l'annuaire ne retombe jamais sur le mot de passe local.

    Repli local reserve au bootstrap : annuaire non configure (premier
    demarrage avant provisionnement du domaine, environnement de test).
    """
    username = req.username.strip().lower()
    client_ip = request.client.host if request.client else "unknown"
    LOGIN_RATE_LIMITER.check_allowed(client_ip, username)

    try:
        directory_verdict = ldap_auth.authenticate(username, req.password)
    except ldap_auth.DirectoryUnavailable as exc:
        # Echec ferme : pas de bypass local quand l'annuaire est requis.
        logging.getLogger("lyux.api").error(
            "Annuaire indisponible lors du login de %s : %s", username, exc
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service d'authentification indisponible.",
        )

    matched = crud.get_user(db, username)

    if directory_verdict is None:
        # Annuaire non configure -> repli local (bootstrap / tests).
        identity_ok = matched is not None and verify_password(
            req.password, matched.password_hash
        )
    else:
        # L'annuaire a tranche : le mot de passe local n'est plus une voie d'acces.
        identity_ok = bool(directory_verdict)

    if not identity_ok:
        LOGIN_RATE_LIMITER.record_failure(client_ip, username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiant ou mot de passe incorrect.",
        )

    # Droits : la table `users` porte le RBAC, jamais l'identite.
    if matched is None:
        LOGIN_RATE_LIMITER.record_failure(client_ip, username)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Compte non provisionne : aucune entree RBAC pour cet identifiant.",
        )
    if matched.status == "disabled" or not matched.is_active:
        LOGIN_RATE_LIMITER.record_failure(client_ip, username)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Compte désactivé.",
        )
    LOGIN_RATE_LIMITER.reset(client_ip, username)

    roles_catalog, matrix = ensure_rbac_state(_STATE)
    user_view = build_user_rbac_view(_user_to_dict(matched), roles_catalog, matrix)

    now = time.time()
    token = _sign_token({
        "sub": matched.username,
        "jti": secrets.token_urlsafe(16),
        "role": user_view["effective_role"],
        "roles": user_view["roles"],
        "display_name": user_view["display_name"],
        "iat": now,
        "exp": int(now) + TOKEN_TTL_SECONDS,
    })

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": TOKEN_TTL_SECONDS,
        "user": user_view,
    }


@router.get("/auth/me")
def auth_me(authorization: Optional[str] = Header(default=None)):
    user_view = _require_auth(authorization)
    roles_catalog, matrix = ensure_rbac_state(_STATE)
    return {
        **user_view,
        "rbac_schema": RBAC_SCHEMA,
        "rbac_schema_version": RBAC_SCHEMA_VERSION,
        "roles_catalog": roles_catalog,
        "permission_matrix": matrix,
    }


@router.post("/auth/logout")
def logout(authorization: Optional[str] = Header(default=None)):
    token = _extract_bearer(authorization)
    if token:
        payload = _verify_token(token)
        if payload and payload.get("jti"):
            with _TOKEN_REVOCATION_LOCK:
                _REVOKED_JTIS.add(str(payload["jti"]))
    return {"status": "ok"}


# ------------------------------------------------------------------------------
# Configuration / Onboarding Établissement (Lycée)
# ------------------------------------------------------------------------------

@router.get("/setup")
def get_setup(db: Session = Depends(get_db)):
    setup = crud.get_setup(db)
    if setup is None:
        return _STATE.get("setup", DEFAULT_SETUP)
    return {
        "configured": setup.configured,
        "school_name": setup.school_name,
        "uai_code": setup.uai_code,
        "academy": setup.academy,
        "school_year": setup.school_year,
        "domain": setup.domain,
        "admin_email": setup.admin_email,
        "timezone": setup.timezone,
        "network": setup.network,
        "modules": setup.modules,
        "enrollment_enabled": setup.enrollment_enabled,
        "auto_update": setup.auto_update,
        "update_window": setup.update_window,
        "default_profiles": setup.default_profiles,
        "updated_at": setup.updated_at.isoformat() if setup.updated_at else None,
    }


@router.post("/setup")
def save_setup(req: SetupPayload, db: Session = Depends(get_db)):
    main_mod = _get_main_module()
    setup_data = {
        "configured": True,
        "school_name": req.school_name.strip(),
        "uai_code": (req.uai_code or "").strip().upper(),
        "academy": (req.academy or "").strip(),
        "school_year": req.school_year.strip(),
        "domain": req.domain.strip() or "lyux.lan",
        "admin_email": req.admin_email.strip() or "administration@lyux.lan",
        "timezone": req.timezone.strip() or "Europe/Paris",
        "network": req.network or DEFAULT_SETUP["network"],
        "modules": req.modules or DEFAULT_SETUP["modules"],
        "enrollment_enabled": req.enrollment_enabled,
        "auto_update": req.auto_update,
        "update_window": req.update_window,
        "default_profiles": req.default_profiles or DEFAULT_SETUP["default_profiles"],
    }
    setup_record = crud.upsert_setup(db, setup_data)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    setup_data["updated_at"] = setup_record.updated_at.isoformat() if setup_record.updated_at else None
    _STATE["setup"] = setup_data

    # Synchronise les réglages serveur actifs
    main_mod.SYSTEM_SETTINGS["enrollment_enabled"] = req.enrollment_enabled
    main_mod.SYSTEM_SETTINGS["auto_update_clients"] = req.auto_update
    if req.modules and "apt_cache" in req.modules:
        main_mod.SYSTEM_SETTINGS["apt_cache_enabled"] = req.modules["apt_cache"]

    created_buildings = 0
    created_rooms = 0
    if req.apply_topology:
        if req.buildings:
            for b in req.buildings:
                bid = b.id.strip().upper()
                if bid:
                    main_mod.BUILDINGS_CATALOG[bid] = {
                        "id": bid,
                        "name": b.name.strip() or bid,
                        "description": (b.description or "").strip(),
                    }
                    created_buildings += 1
        if req.rooms:
            for r in req.rooms:
                rid = r.id.strip().upper()
                if rid:
                    main_mod.ROOM_CATALOG[rid] = {
                        "id": rid,
                        "name": rid,
                        "building_id": r.building_id.strip().upper(),
                        "profile": r.profile,
                        "capacity": r.capacity,
                        "teacher": r.teacher or "",
                    }
                    created_rooms += 1

    _save_state(_STATE)
    return {
        "status": "configured",
        "setup": setup_data,
        "topology_applied": req.apply_topology,
        "created_buildings": created_buildings,
        "created_rooms": created_rooms,
    }


# ------------------------------------------------------------------------------
# Rôles & Permissions
# ------------------------------------------------------------------------------

@router.get("/roles")
def get_roles(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    _require_permission(authorization, "roles.view")
    roles_catalog, matrix = ensure_rbac_state(_STATE)
    valid_ids = {r["id"] for r in roles_catalog}
    counts: Dict[str, int] = {r["id"]: 0 for r in roles_catalog}
    for user in crud.get_all_users(db):
        u_roles = normalize_user_roles(user.roles, user.role, valid_ids)
        for rid in u_roles:
            counts[rid] = counts.get(rid, 0) + 1

    roles_with_counts = []
    for r in roles_catalog:
        item = dict(r)
        item["members"] = counts.get(r["id"], 0)
        roles_with_counts.append(item)

    return {
        "schema": RBAC_SCHEMA,
        "schema_version": RBAC_SCHEMA_VERSION,
        "roles": roles_with_counts,
        "matrix": matrix,
    }


@router.post("/roles")
def create_role(req: RoleCreatePayload, authorization: Optional[str] = Header(default=None)):
    _require_permission(authorization, "roles.manage")
    roles_catalog, matrix = ensure_rbac_state(_STATE)
    raw_id = (req.id or req.name).strip().lower()
    role_id = "".join(c if c.isalnum() or c in ("-", "_") else "-" for c in raw_id).strip("-_")
    role_id = normalize_role_id(role_id)
    if not role_id or any(r["id"] == role_id for r in roles_catalog):
        raise HTTPException(status_code=400, detail="Identifiant de rôle invalide ou déjà existant.")

    priority = max(1, min(int(req.priority), 99))
    new_role = {
        "id": role_id,
        "name": req.name.strip() or role_id,
        "description": req.description.strip(),
        "priority": priority,
        "system": False,
    }
    roles_catalog.append(new_role)
    perms = req.permissions or {}
    for row in matrix:
        key = row.get("key")
        row[role_id] = bool(perms.get(key, False))
    ensure_rbac_state(_STATE)
    _save_state(_STATE)
    return {"status": "created", "role": new_role}


@router.delete("/roles/{role_id}")
def delete_role(
    role_id: str,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    _require_permission(authorization, "roles.manage")
    rid = normalize_role_id(role_id)
    if rid in SYSTEM_ROLE_IDS:
        raise HTTPException(status_code=400, detail="Impossible de supprimer un rôle système par défaut.")
    roles_catalog, matrix = ensure_rbac_state(_STATE)
    if not any(r["id"] == rid for r in roles_catalog):
        raise HTTPException(status_code=404, detail="Rôle introuvable.")
    for user in crud.get_all_users(db):
        user_roles = [role for role in user.roles if role != rid] or ["eleve"]
        view = build_user_rbac_view({**_user_to_dict(user), "roles": user_roles}, roles_catalog, matrix)
        crud.update_user(db, user.username, {"roles": user_roles, "role": view["effective_role"]})
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    _STATE["roles"] = [r for r in roles_catalog if r["id"] != rid]
    for row in matrix:
        row.pop(rid, None)
    ensure_rbac_state(_STATE)
    _save_state(_STATE)
    return {"status": "deleted", "role_id": rid}


@router.put("/roles/permissions")
def update_permissions(req: PermissionUpdatePayload, authorization: Optional[str] = Header(default=None)):
    _require_permission(authorization, "roles.manage")
    _STATE["permission_matrix"] = req.matrix
    _, matrix = ensure_rbac_state(_STATE)
    _save_state(_STATE)
    return {"status": "updated", "matrix": matrix}



# ------------------------------------------------------------------------------
# Sous-routeurs par domaine (ré-exportés pour compatibilité admin_routes)
# ------------------------------------------------------------------------------
from .admin_releases import router as _releases_router  # noqa: E402
from .admin_system import router as _system_router  # noqa: E402
from .admin_profiles import router as _profiles_router  # noqa: E402
from .admin_users import router as _users_router  # noqa: E402
from .admin_ssh import (  # noqa: E402
    router as _ssh_router,
    is_machine_ssh_enabled,
    set_machine_ssh_enabled,
)

router.include_router(_releases_router)
router.include_router(_system_router)
router.include_router(_profiles_router)
router.include_router(_users_router)
router.include_router(_ssh_router)
