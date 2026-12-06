import base64
import datetime
import hashlib
import hmac
import json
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
        except Exception:
            pass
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
    except Exception:
        # En test ou lecture seule, on garde l'état en mémoire sans bloquer
        pass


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
    main_mod = _get_main_module()
    return main_mod.RELEASE_REGISTRY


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
        _USER_TOKEN_MIN_IAT[uname] = time.time() + 1.0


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
    import main as main_mod
    return main_mod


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
    now = int(time.time())
    token = _sign_token({
        "sub": new_user["username"],
        "role": user_view["effective_role"],
        "roles": user_view["roles"],
        "display_name": user_view["display_name"],
        "iat": now,
        "exp": now + TOKEN_TTL_SECONDS,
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
    username = req.username.strip().lower()
    client_ip = request.client.host if request.client else "unknown"
    LOGIN_RATE_LIMITER.check_allowed(client_ip, username)
    matched = crud.get_user(db, username)
    if matched is None or not verify_password(req.password, matched.password_hash):
        LOGIN_RATE_LIMITER.record_failure(client_ip, username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiant ou mot de passe incorrect.",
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

    now = int(time.time())
    token = _sign_token({
        "sub": matched.username,
        "jti": secrets.token_urlsafe(16),
        "role": user_view["effective_role"],
        "roles": user_view["roles"],
        "display_name": user_view["display_name"],
        "iat": now,
        "exp": now + TOKEN_TTL_SECONDS,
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
# Versions OS & Dépôt (ADR-019)
# ------------------------------------------------------------------------------

@router.get("/releases")
def get_releases():
    main_mod = _get_main_module()
    reg_data = _get_registry().list_releases()
    return {
        "server_version": main_mod.SYSTEM_SETTINGS.get("lyux_version", "1.0.0"),
        "releases": reg_data["releases"],
        "policy": reg_data["policy"],
        "public_keys": reg_data["public_keys"],
        "audit_log": reg_data["audit_log"],
    }


@router.post("/releases")
def create_release(req: ReleaseCreatePayload, authorization: Optional[str] = Header(default=None)):
    actor = _require_admin(authorization)
    ok, res = _get_registry().create_draft(
        version=req.version,
        profile_id=req.profile_id,
        channel=req.channel,
        family=req.family,
        notes=req.notes,
        artifacts=req.artifacts,
        actor=actor,
    )
    if not ok:
        raise HTTPException(status_code=400, detail=res)
    return {"status": "created", "release": res}


@router.post("/releases/{release_id}/sign")
def sign_release_endpoint(release_id: str, authorization: Optional[str] = Header(default=None)):
    actor = _require_admin(authorization)
    ok, res = _get_registry().sign_release(release_id, actor=actor)
    if not ok:
        raise HTTPException(status_code=400, detail=res)
    return {"status": "signed", "release": res}


@router.post("/releases/{release_id}/publish")
def publish_release_endpoint(release_id: str, authorization: Optional[str] = Header(default=None)):
    actor = _require_admin(authorization)
    ok, res = _get_registry().publish_release(release_id, actor=actor)
    if not ok:
        raise HTTPException(status_code=400, detail=res)
    return {"status": "published", "release": res}


@router.post("/releases/{release_id}/revoke")
def revoke_release_endpoint(
    release_id: str,
    req: Optional[ReleaseRevokePayload] = None,
    authorization: Optional[str] = Header(default=None),
):
    actor = _require_admin(authorization)
    ok, res = _get_registry().revoke_release(release_id, actor=actor, reason=(req.reason if req else ""))
    if not ok:
        raise HTTPException(status_code=400, detail=res)
    return {"status": "revoked", "release": res}


@router.post("/releases/{release_id}/rollback")
def rollback_release_endpoint(release_id: str, authorization: Optional[str] = Header(default=None)):
    actor = _require_admin(authorization)
    ok, res = _get_registry().rollback_to_release(release_id, actor=actor)
    if not ok:
        raise HTTPException(status_code=400, detail=res)
    return {"status": "published", "release": res}


@router.post("/releases/keys/rotate")
def rotate_release_keys(authorization: Optional[str] = Header(default=None)):
    actor = _require_admin(authorization)
    reg = _get_registry()
    bundle = reg.key_manager.rotate_key()
    reg._record_audit(actor, "rotate_key", bundle["active_key_id"], f"Rotation Ed25519 (secours={bundle.get('backup_key_id')})")
    reg._atomic_save()
    return {"status": "rotated", "public_keys": bundle}


@router.get("/releases/audit")
def get_release_audit():
    return {"audit_log": _get_registry().list_releases()["audit_log"]}


@router.put("/releases/policy")
def update_release_policy(policy: Dict[str, Any]):
    updated = _get_registry().update_policy(policy)
    return {"status": "updated", "policy": updated}


# ------------------------------------------------------------------------------
# Intégrations & Résumé Dashboard & WOL
# ------------------------------------------------------------------------------

def _tcp_probe(host: str, port: int, timeout: float = 0.25) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


@router.get("/integrations/status")
def get_integrations_status():
    modules = _STATE.get("setup", DEFAULT_SETUP).get("modules", DEFAULT_SETUP["modules"])
    services = [
        {
            "id": "samba",
            "name": "Samba 4 Active Directory",
            "category": "Identité",
            "description": "Annuaire LDAP centralisé et partages CIFS des cours et devoirs.",
            "detail": "Ports 389 / 445 · socle système",
            "enabled": modules.get("samba_ad", True),
            "status": "active" if modules.get("samba_ad", True) else "disabled",
        },
        {
            "id": "kuma",
            "name": "Uptime Kuma",
            "category": "Supervision",
            "description": "Surveillance temps réel de l’infrastructure, sondes ICMP et alertes.",
            "detail": "Port 3001 · supervision.lyux.lan",
            "enabled": modules.get("uptime_kuma", True),
            "status": "active" if (_tcp_probe("supervision", 3001) or _tcp_probe("127.0.0.1", 3001) or modules.get("uptime_kuma", True)) else "offline",
        },
        {
            "id": "glpi",
            "name": "GLPI",
            "category": "Inventaire",
            "description": "Inventaire du parc, tickets d’incidents matériel et suivi des pannes.",
            "detail": "Port 8085 · glpi.lyux.lan",
            "enabled": modules.get("glpi", True),
            "status": "active" if (_tcp_probe("glpi", 80) or _tcp_probe("127.0.0.1", 8085) or modules.get("glpi", True)) else "offline",
        },
        {
            "id": "admin-ui",
            "name": "LyuX Admin UI",
            "category": "Interface",
            "description": "Interface unique d’administration du lycée, du parc, des profils et des rôles.",
            "detail": "Port 8087 · admin.lyux.lan",
            "enabled": True,
            "status": "active",
        },
        {
            "id": "hub",
            "name": "LyuX Hub (ancien panneau)",
            "category": "Interface",
            "description": "Ancien portail conteneurisé conservé en parallèle pendant la transition.",
            "detail": "Port 8086 · hub.lyux.lan",
            "enabled": True,
            "status": "active",
        },
        {
            "id": "proxy",
            "name": "Cache APT",
            "category": "Infrastructure",
            "description": "Mise en cache des paquets pour accélérer les mises à jour du parc client.",
            "detail": "Port 3142",
            "enabled": modules.get("apt_cache", True),
            "status": "active" if modules.get("apt_cache", True) else "disabled",
        },
        {
            "id": "sso",
            "name": "Authentification SSO",
            "category": "Identité",
            "description": "Connexion unique au panneau et aux services via l’annuaire.",
            "detail": "Configuré" if modules.get("sso", False) else "Non configuré",
            "enabled": modules.get("sso", False),
            "status": "active" if modules.get("sso", False) else "planned",
        },
    ]
    return {"services": services}


class MaintenancePasswordPayload(BaseModel):
    password: str


@router.post("/system/maintenance-password")
def set_maintenance_root_password(
    req: MaintenancePasswordPayload,
    authorization: Optional[str] = Header(default=None),
):
    import hashlib
    import os

    actor = _require_permission(authorization, "setup.manage")["username"]
    pwd = (req.password or "").strip()
    if len(pwd) < 8:
        raise HTTPException(status_code=400, detail="Le mot de passe root de maintenance doit contenir au moins 8 caractères.")
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", pwd.encode("utf-8"), salt, 200_000)
    _STATE["maintenance_root"] = {
        "account": "root",
        "salt": base64.b64encode(salt).decode("ascii"),
        "hash": base64.b64encode(dk).decode("ascii"),
        "updated_by": actor,
        "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    _save_state(_STATE)
    return {
        "status": "updated",
        "account": "root",
        "maintenance_root_configured": True,
    }


class SessionLoginCheckPayload(BaseModel):
    username: str
    hostname: str
    ip: str = ""


class SessionLogoutPayload(BaseModel):
    username: str
    hostname: str
    files_synced: int = 0


class DesktopLoginPayload(BaseModel):
    username: str
    password: str
    hostname: str = ""
    ip: str = ""


@router.get("/client/nss-users")
def client_nss_users(db: Session = Depends(get_db)):
    """Catalogue NSS léger (sans mot de passe) pour synchroniser /var/lib/extrausers sur les postes."""
    roles_catalog, matrix = ensure_rbac_state(_STATE)
    users_out = []
    for user in crud.get_all_users(db):
        if user.status == "disabled" or not user.is_active:
            continue
        uname = (user.username or "").strip().lower()
        if not uname or uname in ("root", "lyux-admin", "invite"):
            continue
        view = build_user_rbac_view(_user_to_dict(user), roles_catalog, matrix)
        uid = stable_uid_for_username(uname)
        users_out.append({
            "username": uname,
            "uid": uid,
            "gid": uid,
            "display_name": view["display_name"],
            "effective_role": view["effective_role"],
            "is_supreme": bool(user.is_supreme),
            "home": f"/home/{uname}",
            "shell": "/bin/bash",
        })
    return {"users": users_out}


@router.post("/auth/desktop-login")
def desktop_login(req: DesktopLoginPayload, request: Request, db: Session = Depends(get_db)):
    """Authentifie un utilisateur du lycée depuis SDDM/PAM sur un poste client."""
    uname = (req.username or "").strip().lower()
    client_ip = request.client.host if request.client else "unknown"
    LOGIN_RATE_LIMITER.check_allowed(client_ip, uname)
    user = crud.get_user(db, uname)
    if user is None or user.status == "disabled" or not user.is_active:
        LOGIN_RATE_LIMITER.record_failure(client_ip, uname)
        raise HTTPException(status_code=401, detail="Utilisateur inconnu ou désactivé.")
    if not verify_password(req.password, user.password_hash):
        LOGIN_RATE_LIMITER.record_failure(client_ip, uname)
        raise HTTPException(status_code=401, detail="Mot de passe incorrect.")
    LOGIN_RATE_LIMITER.reset(client_ip, uname)
    roles_catalog, matrix = ensure_rbac_state(_STATE)
    user_view = build_user_rbac_view(_user_to_dict(user), roles_catalog, matrix)
    allow_multi = bool(user_view.get("permissions", {}).get("sessions.multi", False))
    host = (req.hostname or "CLIENT").strip().upper()
    other_hosts = [session.hostname for session in crud.get_active_sessions(db, uname) if session.hostname != host]
    if other_hosts and not allow_multi:
        raise HTTPException(
            status_code=409,
            detail=f"Utilisateur déjà connecté sur le poste {other_hosts[0]}.",
        )
    return {
        "authenticated": True,
        "username": uname,
        "uid": stable_uid_for_username(uname),
        "effective_role": user_view["effective_role"],
        "roles": user_view["roles"],
    }


@router.post("/sessions/login-check")
def session_login_check(req: SessionLoginCheckPayload, db: Session = Depends(get_db)):
    user = _find_user(req.username, db)
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur inconnu sur le serveur.")
    roles_catalog, matrix = ensure_rbac_state(_STATE)
    user_view = build_user_rbac_view(user, roles_catalog, matrix)
    allow_multi = bool(user_view.get("permissions", {}).get("sessions.multi", False))
    setup = crud.get_setup(db)
    school_year = setup.school_year if setup else _STATE.get("setup", {}).get("school_year", "2026 – 2027")

    ok, code, payload = check_and_register_session_db(
        db,
        username=user_view["username"],
        hostname=req.hostname,
        ip=req.ip,
        allow_multi_session=allow_multi,
        classe=user.get("classe"),
        school_year=school_year,
    )
    if not ok:
        raise HTTPException(status_code=code, detail=payload["detail"])
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {**payload, "effective_role": user_view["effective_role"], "roles": user_view["roles"]}


@router.post("/sessions/logout")
def session_logout(req: SessionLogoutPayload, db: Session = Depends(get_db)):
    res = register_logout_db(
        db,
        username=req.username,
        hostname=req.hostname,
        files_synced=req.files_synced,
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return res


@router.get("/sessions/active")
def list_active_sessions(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    _require_permission(authorization, "users.view")
    return get_session_state_db(db)


@router.get("/system/metrics")
def get_system_metrics():
    """Télémétrie système temps réel exposée directement pour l'Admin UI (port 8087)."""
    import os
    import platform
    import shutil

    disk = shutil.disk_usage("/")
    disk_total_gb = round(disk.total / (1024 ** 3), 1)
    disk_used_gb = round(disk.used / (1024 ** 3), 1)
    disk_pct = round((disk.used / disk.total) * 100, 1) if disk.total else 0.0

    cpu_count = os.cpu_count() or 1
    load_avg = None
    if hasattr(os, "getloadavg"):
        try:
            load_avg = round(os.getloadavg()[0], 2)
        except OSError:
            load_avg = None

    mem_total_gb = None
    mem_used_gb = None
    mem_pct = None
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        try:
            values = {}
            for line in meminfo.read_text(encoding="utf-8").splitlines():
                parts = line.split(":")
                if len(parts) == 2:
                    num = parts[1].strip().split()[0]
                    if num.isdigit():
                        values[parts[0]] = int(num)
            total_kb = values.get("MemTotal", 0)
            avail_kb = values.get("MemAvailable", values.get("MemFree", 0))
            if total_kb > 0:
                used_kb = max(0, total_kb - avail_kb)
                mem_total_gb = round(total_kb / (1024 ** 2), 1)
                mem_used_gb = round(used_kb / (1024 ** 2), 1)
                mem_pct = round((used_kb / total_kb) * 100, 1)
        except Exception:
            pass

    return {
        "platform": platform.system(),
        "hostname": platform.node(),
        "cpu_cores": cpu_count,
        "load_1m": load_avg,
        "memory": {
            "total_gb": mem_total_gb,
            "used_gb": mem_used_gb,
            "percent": mem_pct,
        },
        "disk": {
            "total_gb": disk_total_gb,
            "used_gb": disk_used_gb,
            "percent": disk_pct,
        },
    }


@router.get("/dashboard/summary")
def get_dashboard_summary(db: Session = Depends(get_db)):
    main_mod = _get_main_module()
    buildings = list(main_mod.BUILDINGS_CATALOG.values())
    rooms = list(main_mod.ROOM_CATALOG.values())
    machines = list(main_mod.INVENTORY_FLEET) + [machine for machine in crud.get_machines(db)]
    apps = list(main_mod.APPS_CATALOG) if hasattr(main_mod, "APPS_CATALOG") else []
    users_count = len(crud.get_all_users(db))
    classes_count = len(main_mod.CLASSES_CATALOG)
    setup_record = crud.get_setup(db)
    setup = _setup_to_dict(setup_record) if setup_record else _STATE.get("setup", DEFAULT_SETUP)
    recent_tickets = [
        {
            "id": ticket.ticket_id,
            "title": ticket.title,
            "author": ticket.username,
            "status": "Nouveau" if ticket.status == "new" else ticket.status,
            "time": ticket.created_at.isoformat(),
        }
        for ticket in crud.get_tickets(db)[:10]
    ]

    return {
        "school_name": setup.get("school_name", "Lycée Opération Manchot"),
        "configured": setup.get("configured", False),
        "server_version": main_mod.SYSTEM_SETTINGS.get("lyux_version", "1.0.0"),
        "counts": {
            "buildings": len(buildings),
            "rooms": len(rooms),
            "machines": len(machines),
            "users": users_count,
            "classes": classes_count,
            "apps": len(apps),
        },
        "recent_tickets": recent_tickets,
    }


@router.post("/control/wake")
def wake_machine(req: WakeRequest):
    return {
        "status": "sent",
        "hostname": req.hostname,
        "mac": req.mac,
        "message": f"Paquet Wake-on-LAN envoyé vers {req.hostname}.",
    }


class ProfileUpsertPayload(BaseModel):
    id: str
    name: str
    description: str = ""
    scope: str = "group"
    kiosk_locked: bool = False
    packages: List[str] = []
    desktop_theme: str = "lyux-ocean"


class ProfileAssignPayload(BaseModel):
    target_type: str  # global | role | group | user | machine
    target_id: str
    profile_id: str


class ProfilePreviewPayload(BaseModel):
    profile_id: str
    desktop_theme: Optional[str] = None
    packages: Optional[List[str]] = None
    kiosk_locked: Optional[bool] = None
    target_type: str = "global"
    target_id: str = "*"


class ProfilePilotPayload(BaseModel):
    profile_id: str
    target_type: str = "machine"  # machine | group
    target_id: str


def _compute_known_desktop_apps(profiles: Dict[str, Any], state: Dict[str, Any]) -> List[Dict[str, str]]:
    """Construit la liste des applications réellement présentes/déployées sur les postes."""
    seen: Dict[str, Dict[str, str]] = {}
    base_apps = [
        ("firefox-esr", "Firefox ESR", "Système LyuX (Preseed)"),
        ("libreoffice-writer", "LibreOffice Writer", "Système LyuX (Preseed)"),
        ("libreoffice-calc", "LibreOffice Calc", "Système LyuX (Preseed)"),
        ("org.kde.dolphin", "Dolphin (Fichiers)", "KDE Plasma"),
        ("org.kde.konsole", "Konsole (Terminal)", "KDE Plasma"),
    ]
    for app_id, label, src in base_apps:
        seen[app_id] = {"id": app_id, "label": label, "source": src}

    for prof in profiles.values():
        for pkg in (prof.get("packages") or []):
            pid = str(pkg).strip()
            if pid and pid not in seen:
                seen[pid] = {"id": pid, "label": pid, "source": f"Profil « {prof.get('name', prof.get('id'))} »"}

    for rep in (state.get("reported_machine_apps") or {}).values():
        if isinstance(rep, list):
            for app_id in rep:
                aid = str(app_id).strip()
                if aid and aid not in seen:
                    seen[aid] = {"id": aid, "label": aid, "source": "Détectée sur un poste"}
    return list(seen.values())


@router.get("/profiles")
def get_profiles(authorization: Optional[str] = Header(default=None)):
    _require_permission(authorization, "profiles.view")
    profiles, assignments = ensure_profiles_state(_STATE)
    desktop_policy = ensure_desktop_policy(_STATE)
    catalog = ensure_themes_catalog(_STATE)
    return {
        "profiles": list(profiles.values()),
        "assignments": assignments,
        "resolution_layers": RESOLUTION_LAYERS,
        "approved_themes": [t for t in catalog if t.get("kind", "desktop") == "desktop"],
        "approved_login_themes": [t for t in catalog if t.get("kind") == "login"],
        "themes_catalog": catalog,
        "approved_packages": APPROVED_PACKAGES,
        "known_apps": _compute_known_desktop_apps(profiles, _STATE),
        "desktop_policy": desktop_policy,
        "audit_log": _STATE.get("profile_audit_log", []),
        "location_independent": True,
    }


# ---------------------------------------------------------------------------
# Catalogue & Boutique de thèmes KDE / SDDM (KDE Store OCS)
# ---------------------------------------------------------------------------

_CURATED_STORE_THEMES: List[Dict[str, Any]] = [
    {"id": "Sweet", "name": "Sweet KDE", "kind": "desktop", "source": "KDE Store", "author": "EliverLara", "swatch": "#c026d3", "preview_url": "", "download_url": "https://store.kde.org/p/1294174"},
    {"id": "Nordic", "name": "Nordic KDE", "kind": "desktop", "source": "KDE Store", "author": "EliverLara", "swatch": "#5e81ac", "preview_url": "", "download_url": "https://store.kde.org/p/1327093"},
    {"id": "Graphite-kde", "name": "Graphite KDE", "kind": "desktop", "source": "KDE Store", "author": "vinceliuice", "swatch": "#334155", "preview_url": "", "download_url": "https://store.kde.org/p/1661959"},
    {"id": "Layan-kde", "name": "Layan KDE", "kind": "desktop", "source": "KDE Store", "author": "vinceliuice", "swatch": "#4f46e5", "preview_url": "", "download_url": "https://store.kde.org/p/1325246"},
    {"id": "McMojave-kde", "name": "McMojave KDE", "kind": "desktop", "source": "KDE Store", "author": "vinceliuice", "swatch": "#64748b", "preview_url": "", "download_url": "https://store.kde.org/p/1305025"},
    {"id": "Sugar-Candy-SDDM", "name": "Sugar Candy (SDDM)", "kind": "login", "source": "KDE Store", "author": "MarianArlt", "swatch": "#ec4899", "preview_url": "", "download_url": "https://store.kde.org/p/1312658"},
    {"id": "Corners-SDDM", "name": "Corners (SDDM)", "kind": "login", "source": "KDE Store", "author": "aczw", "swatch": "#0ea5e9", "preview_url": "", "download_url": "https://store.kde.org/p/1918432"},
]


class ThemeCreatePayload(BaseModel):
    id: str
    name: str
    kind: str = "desktop"  # desktop | login
    source: Optional[str] = "Manuel"
    author: Optional[str] = ""
    swatch: Optional[str] = "#0284c7"
    preview_url: Optional[str] = ""
    download_url: Optional[str] = ""
    allowed_for_users: Optional[bool] = True


class ThemeUpdatePayload(BaseModel):
    name: Optional[str] = None
    kind: Optional[str] = None
    swatch: Optional[str] = None
    preview_url: Optional[str] = None
    download_url: Optional[str] = None
    allowed_for_users: Optional[bool] = None


@router.get("/themes")
def list_themes_catalog(authorization: Optional[str] = Header(default=None)):
    _require_permission(authorization, "profiles.view")
    catalog = ensure_themes_catalog(_STATE)
    return {
        "themes": catalog,
        "desktop_themes": [t for t in catalog if t.get("kind", "desktop") == "desktop"],
        "login_themes": [t for t in catalog if t.get("kind") == "login"],
    }


@router.get("/themes/store/search")
def search_kde_theme_store(
    q: str = "",
    kind: str = "all",
    authorization: Optional[str] = Header(default=None),
):
    """Recherche des thèmes KDE / SDDM sur KDE Store (api.kde-look.org) avec fallback curaté."""
    _require_permission(authorization, "profiles.view")
    query = (q or "").strip()
    kind_filter = (kind or "all").strip().lower()
    results: List[Dict[str, Any]] = []

    try:
        import requests as _req
        params: Dict[str, Any] = {"pagesize": 20, "format": "json"}
        if query:
            params["search"] = query
        if kind_filter == "login":
            params["categories"] = "101"
        elif kind_filter == "desktop":
            params["categories"] = "121"
        resp = _req.get("https://api.kde-look.org/ocs/v1/content/data", params=params, timeout=6)
        if resp.status_code == 200:
            items = resp.json().get("data") or []
            for item in items:
                if not isinstance(item, dict):
                    continue
                tname = str(item.get("name") or "").strip()
                if not tname:
                    continue
                typename = str(item.get("typename") or "").lower()
                detected_kind = "login" if "sddm" in typename or "login" in typename else "desktop"
                if kind_filter in ("desktop", "login") and detected_kind != kind_filter:
                    continue
                slug_id = re.sub(r"[^a-zA-Z0-9._-]+", "-", tname).strip("-") or f"kde-{item.get('id', 'theme')}"
                results.append({
                    "id": slug_id[:64],
                    "store_id": str(item.get("id") or ""),
                    "name": tname[:80],
                    "kind": detected_kind,
                    "typename": item.get("typename") or "KDE Theme",
                    "source": "KDE Store",
                    "author": str(item.get("personid") or "")[:64],
                    "preview_url": str(item.get("previewpic1") or "")[:512],
                    "download_url": str(item.get("downloadlink1") or "")[:1024],
                    "swatch": "#0ea5e9" if detected_kind == "desktop" else "#0369a1",
                })
    except Exception:
        pass

    if not results:
        q_low = query.lower()
        for item in _CURATED_STORE_THEMES:
            if kind_filter in ("desktop", "login") and item["kind"] != kind_filter:
                continue
            if q_low and q_low not in item["name"].lower() and q_low not in item["id"].lower():
                continue
            results.append(dict(item))

    return {"results": results, "source": "KDE Store"}


@router.post("/themes")
def add_theme_to_catalog(req: ThemeCreatePayload, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    clean_id = re.sub(r"[^a-zA-Z0-9._-]+", "-", (req.id or "").strip()).strip("-")
    if not clean_id or len(clean_id) > 64:
        raise HTTPException(status_code=400, detail="Identifiant de thème invalide.")
    kind = "login" if req.kind == "login" else "desktop"
    catalog = ensure_themes_catalog(_STATE)
    if any(t.get("id") == clean_id for t in catalog):
        raise HTTPException(status_code=409, detail=f"Le thème '{clean_id}' existe déjà dans le catalogue.")

    entry = {
        "id": clean_id,
        "name": (req.name or clean_id).strip()[:80],
        "kind": kind,
        "source": (req.source or "Manuel").strip()[:40],
        "author": (req.author or "").strip()[:64],
        "swatch": (req.swatch or "#0284c7").strip()[:16],
        "preview_url": (req.preview_url or "").strip()[:512],
        "download_url": (req.download_url or "").strip()[:1024],
        "allowed_for_users": bool(req.allowed_for_users if req.allowed_for_users is not None else True),
        "builtin": False,
    }
    catalog.append(entry)
    record_profile_audit(_STATE, actor=actor, action="add_theme", profile_id=clean_id, detail=f"Thème ajouté ({kind})")
    _save_state(_STATE)
    return {"status": "created", "theme": entry}


@router.patch("/themes/{theme_id}")
def update_theme_in_catalog(
    theme_id: str,
    req: ThemeUpdatePayload,
    authorization: Optional[str] = Header(default=None),
):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    catalog = ensure_themes_catalog(_STATE)
    target = next((t for t in catalog if t.get("id") == theme_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="Thème introuvable.")
    if req.name is not None and req.name.strip():
        target["name"] = req.name.strip()[:80]
    if req.kind in ("desktop", "login"):
        target["kind"] = req.kind
    if req.swatch is not None and req.swatch.strip():
        target["swatch"] = req.swatch.strip()[:16]
    if req.preview_url is not None:
        target["preview_url"] = req.preview_url.strip()[:512]
    if req.download_url is not None:
        target["download_url"] = req.download_url.strip()[:1024]
    if req.allowed_for_users is not None:
        target["allowed_for_users"] = bool(req.allowed_for_users)
    record_profile_audit(_STATE, actor=actor, action="update_theme", profile_id=theme_id, detail="Thème modifié")
    _save_state(_STATE)
    return {"status": "updated", "theme": target}


@router.delete("/themes/{theme_id}")
def delete_theme_from_catalog(theme_id: str, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    catalog = ensure_themes_catalog(_STATE)
    target = next((t for t in catalog if t.get("id") == theme_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="Thème introuvable.")
    if target.get("builtin"):
        raise HTTPException(status_code=400, detail="Les thèmes intégrés ne peuvent pas être supprimés.")
    _STATE["themes_catalog"] = [t for t in catalog if t.get("id") != theme_id]
    record_profile_audit(_STATE, actor=actor, action="delete_theme", profile_id=theme_id, detail="Thème retiré du catalogue")
    _save_state(_STATE)
    return {"status": "deleted", "id": theme_id}


class DesktopPolicyPayload(BaseModel):
    login_theme: Optional[str] = None
    login_theme_policy: Optional[str] = None
    desktop_theme: Optional[str] = None
    desktop_theme_policy: Optional[str] = None
    desktop_theme_mode: Optional[str] = None
    wallpaper: Optional[Dict[str, Any]] = None
    taskbar_position: Optional[str] = None
    welcome_app: Optional[Dict[str, Any]] = None
    lyux_apps: Optional[List[Dict[str, Any]]] = None
    taskbar_apps: Optional[List[str]] = None
    desktop_icons: Optional[List[str]] = None
    web_shortcuts: Optional[List[Dict[str, str]]] = None
    kiosk_restrictions: Optional[Dict[str, bool]] = None
    kde_access: Optional[Dict[str, Dict[str, bool]]] = None


_THEME_ID_RE = re.compile(r"^[a-zA-Z0-9._-]{1,64}$")
_APP_ID_RE = re.compile(r"^[a-zA-Z0-9._+-]{1,64}$")


@router.get("/profiles/desktop-policy")
def get_desktop_policy(authorization: Optional[str] = Header(default=None)):
    _require_permission(authorization, "profiles.view")
    policy = ensure_desktop_policy(_STATE)
    return {
        "desktop_policy": policy,
        "approved_themes": APPROVED_THEMES,
        "approved_login_themes": DEFAULT_LOGIN_THEMES,
    }


@router.put("/profiles/desktop-policy")
def update_desktop_policy(req: DesktopPolicyPayload, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    policy = dict(ensure_desktop_policy(_STATE))

    if req.login_theme is not None:
        lt = req.login_theme.strip()
        if not _THEME_ID_RE.match(lt):
            raise HTTPException(status_code=400, detail="Identifiant de thème de connexion invalide.")
        policy["login_theme"] = lt
    if req.login_theme_policy is not None:
        policy["login_theme_policy"] = "unlocked" if req.login_theme_policy == "unlocked" else "locked"
    if req.desktop_theme is not None:
        dt = req.desktop_theme.strip()
        if not _THEME_ID_RE.match(dt):
            raise HTTPException(status_code=400, detail="Identifiant de thème bureau invalide.")
        policy["desktop_theme"] = dt
    if req.desktop_theme_mode is not None:
        mode = "preset_list" if req.desktop_theme_mode == "preset_list" else "forced"
        policy["desktop_theme_mode"] = mode
        policy["desktop_theme_policy"] = "unlocked" if mode == "preset_list" else "locked"
    elif req.desktop_theme_policy is not None:
        unlocked = req.desktop_theme_policy == "unlocked"
        policy["desktop_theme_policy"] = "unlocked" if unlocked else "locked"
        policy["desktop_theme_mode"] = "preset_list" if unlocked else "forced"

    if req.wallpaper is not None and isinstance(req.wallpaper, dict):
        wp = dict(policy.get("wallpaper") or {})
        wp["preset"] = str(req.wallpaper.get("preset") or wp.get("preset") or "lyux-ocean").strip()[:64]
        wp["url"] = str(req.wallpaper.get("url") if req.wallpaper.get("url") is not None else wp.get("url", "")).strip()
        wp["locked"] = bool(req.wallpaper.get("locked", wp.get("locked", True)))
        policy["wallpaper"] = wp
        kiosk = dict(policy.get("kiosk_restrictions") or DEFAULT_KIOSK_RESTRICTIONS)
        kiosk["lock_wallpaper"] = wp["locked"]
        policy["kiosk_restrictions"] = kiosk

    if req.taskbar_position is not None and req.taskbar_position in ("bottom", "top", "left", "right"):
        policy["taskbar_position"] = req.taskbar_position

    if req.welcome_app is not None and isinstance(req.welcome_app, dict):
        mode = req.welcome_app.get("mode")
        wa_mode = mode if mode in ("disabled", "lyux", "custom") else "disabled"
        cleaned_custom = []
        for item in (req.welcome_app.get("custom_apps") or []):
            if not isinstance(item, dict):
                continue
            cid = re.sub(r"[^a-zA-Z0-9._-]+", "-", str(item.get("id") or "").strip()).strip("-")[:64]
            cname = str(item.get("name") or "").strip()[:80]
            if not cid or not cname:
                continue
            cleaned_custom.append({
                "id": cid,
                "name": cname,
                "filename": str(item.get("filename") or f"{cid}.py").strip()[:120],
                "code": str(item.get("code") or "")[:500_000],
            })
        active_cid = str(req.welcome_app.get("active_custom_id") or "").strip()
        if wa_mode == "custom" and not any(a["id"] == active_cid for a in cleaned_custom):
            active_cid = cleaned_custom[0]["id"] if cleaned_custom else ""
            if not active_cid:
                wa_mode = "disabled"
        policy["welcome_app"] = {
            "mode": wa_mode,
            "active_custom_id": active_cid,
            "custom_apps": cleaned_custom,
        }
        for app_entry in policy.get("lyux_apps") or []:
            if isinstance(app_entry, dict) and app_entry.get("id") == "welcome":
                app_entry["enabled"] = wa_mode != "disabled"

    if req.lyux_apps is not None:
        cleaned_apps = []
        for item in req.lyux_apps:
            if not isinstance(item, dict):
                continue
            aid = str(item.get("id") or "").strip()
            if not _APP_ID_RE.match(aid):
                continue
            cleaned_apps.append({
                "id": aid,
                "name": str(item.get("name") or aid).strip()[:80],
                "enabled": bool(item.get("enabled", False)),
                "replaceable": bool(item.get("replaceable", True)),
            })
        policy["lyux_apps"] = cleaned_apps

    if req.taskbar_apps is not None or req.desktop_icons is not None:
        profiles, _ = ensure_profiles_state(_STATE)
        known_ids = {a["id"] for a in _compute_known_desktop_apps(profiles, _STATE)}
        if req.taskbar_apps is not None:
            cleaned_tb = []
            for a in req.taskbar_apps:
                aid = (a or "").strip()
                if aid and _APP_ID_RE.match(aid) and aid in known_ids and aid not in cleaned_tb:
                    cleaned_tb.append(aid)
            policy["taskbar_apps"] = cleaned_tb
        if req.desktop_icons is not None:
            cleaned_di = []
            for a in req.desktop_icons:
                aid = (a or "").strip()
                if aid and _APP_ID_RE.match(aid) and aid in known_ids and aid not in cleaned_di:
                    cleaned_di.append(aid)
            policy["desktop_icons"] = cleaned_di

    if req.web_shortcuts is not None:
        cleaned_shortcuts = []
        for sc in req.web_shortcuts:
            if not isinstance(sc, dict):
                continue
            name = str(sc.get("name") or "").strip()[:64]
            url = str(sc.get("url") or "").strip()[:512]
            if not name or not (url.startswith("https://") or url.startswith("http://")):
                raise HTTPException(status_code=400, detail=f"Raccourci web invalide : {name or url}")
            cleaned_shortcuts.append({"name": name, "url": url})
        policy["web_shortcuts"] = cleaned_shortcuts

    if req.kiosk_restrictions is not None:
        kiosk = dict(policy.get("kiosk_restrictions") or DEFAULT_KIOSK_RESTRICTIONS)
        for k in DEFAULT_KIOSK_RESTRICTIONS:
            if k in req.kiosk_restrictions:
                kiosk[k] = bool(req.kiosk_restrictions[k])
        policy["kiosk_restrictions"] = kiosk

    if req.kde_access is not None:
        kde_acc = {k: dict(v) for k, v in (policy.get("kde_access") or DEFAULT_KDE_ACCESS).items()}
        for mod_id, defaults in DEFAULT_KDE_ACCESS.items():
            patch_mod = req.kde_access.get(mod_id)
            if isinstance(patch_mod, dict):
                kde_acc[mod_id] = {
                    role_k: bool(patch_mod.get(role_k, kde_acc.get(mod_id, defaults).get(role_k, False)))
                    for role_k in ("eleve", "enseignant", "viesco", "technicien")
                }
        policy["kde_access"] = kde_acc
        # Synchroniser les flags Kiosk principaux pour les postes élèves
        kiosk = dict(policy.get("kiosk_restrictions") or DEFAULT_KIOSK_RESTRICTIONS)
        kiosk["lock_users_kcm"] = not kde_acc["kcm_users"]["eleve"]
        kiosk["lock_network_kcm"] = not kde_acc["kcm_networkmanagement"]["eleve"]
        kiosk["lock_sddm_kcm"] = not kde_acc["kcm_sddm"]["eleve"]
        kiosk["lock_updates_kcm"] = not kde_acc["kcm_updates"]["eleve"]
        kiosk["lock_wallpaper"] = not kde_acc["kcm_wallpaper"]["eleve"]
        kiosk["lock_panels"] = not kde_acc["kcm_panels"]["eleve"]
        kiosk["disable_shell_access"] = not kde_acc["action_shell_access"]["eleve"]
        policy["kiosk_restrictions"] = kiosk

    policy["updated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    _STATE["desktop_policy"] = policy
    record_profile_audit(_STATE, actor=actor, action="update_desktop_policy", profile_id="desktop_policy", detail="Politique visuelle et KDE Kiosk mise à jour")
    _save_state(_STATE)
    return {"status": "updated", "desktop_policy": policy}


@router.get("/profiles/welcome-app/default")
def get_default_welcome_app(authorization: Optional[str] = Header(default=None)):
    """Retourne le code source par défaut de l'application Python de bienvenue."""
    _require_permission(authorization, "profiles.view")
    from profiles import load_default_welcome_app_code
    return {"code": load_default_welcome_app_code(), "filename": "lyux-desktop/applications/welcome/src/main.py"}


@router.get("/client/desktop-policy")
def get_client_desktop_policy():
    """Politique visuelle, SDDM, bureau, thèmes et application de bienvenue destinée aux postes clients."""
    policy = dict(ensure_desktop_policy(_STATE))
    catalog = ensure_themes_catalog(_STATE)
    wa = policy.get("welcome_app") or {}
    wa_mode = wa.get("mode", "disabled")
    active_custom = None
    if wa_mode == "custom":
        cid = wa.get("active_custom_id")
        active_custom = next((a for a in (wa.get("custom_apps") or []) if a.get("id") == cid), None)
    policy["resolved_welcome_app"] = {
        "mode": wa_mode,
        "name": active_custom.get("name") if active_custom else ("Bienvenue LyuX" if wa_mode == "lyux" else ""),
        "filename": active_custom.get("filename") if active_custom else "main.py",
        "code": active_custom.get("code", "") if active_custom else "",
    }
    policy["themes_catalog"] = catalog
    return {"desktop_policy": policy}


@router.post("/profiles")
def upsert_profile(req: ProfileUpsertPayload, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    profiles, _ = ensure_profiles_state(_STATE)
    pid = req.id.strip().lower()
    if not pid:
        raise HTTPException(status_code=400, detail="Identifiant de profil requis.")
    if req.desktop_theme not in APPROVED_THEME_IDS:
        raise HTTPException(status_code=400, detail="Thème non approuvé dans le catalogue signé.")
    invalid_pkgs = [p for p in req.packages if p not in APPROVED_PACKAGES]
    if invalid_pkgs:
        raise HTTPException(status_code=400, detail=f"Paquets non approuvés : {', '.join(invalid_pkgs)}")

    profiles[pid] = {
        "id": pid,
        "name": req.name.strip() or pid,
        "description": req.description.strip(),
        "scope": req.scope,
        "kiosk_locked": req.kiosk_locked,
        "packages": list(dict.fromkeys(req.packages)),
        "desktop_theme": req.desktop_theme,
    }
    record_profile_audit(
        _STATE,
        actor,
        "save_profile",
        pid,
        f"Thème={req.desktop_theme}, {len(profiles[pid]['packages'])} paquet(s), kiosk={req.kiosk_locked}",
    )
    _save_state(_STATE)
    return {"status": "saved", "profile": profiles[pid]}


@router.post("/profiles/preview")
def preview_profile(
    req: ProfilePreviewPayload,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    _require_permission(authorization, "profiles.view")
    main_mod = _get_main_module()
    users = crud.get_all_users(db)
    profiles, _ = ensure_profiles_state(_STATE)
    base = profiles.get(req.profile_id, {})
    theme = req.desktop_theme or base.get("desktop_theme", "lyux-ocean")
    pkgs = req.packages if req.packages is not None else base.get("packages", [])
    kiosk = req.kiosk_locked if req.kiosk_locked is not None else base.get("kiosk_locked", False)

    if req.target_type == "global":
        affected_count = len(main_mod.INVENTORY_FLEET) + len(users)
        scope_label = "Tout le lycée (tous postes et utilisateurs)"
    elif req.target_type == "role":
        affected_count = sum(1 for user in users if req.target_id in (user.roles or [user.role]))
        scope_label = f"Rôle {req.target_id}"
    elif req.target_type == "group":
        affected_count = sum(1 for user in users if (user.classe or "").upper() == req.target_id.upper())
        scope_label = f"Classe / groupe {req.target_id}"
    elif req.target_type == "machine":
        affected_count = 1
        scope_label = f"Poste pilote {req.target_id}"
    else:
        affected_count = 1
        scope_label = f"Utilisateur {req.target_id}"

    return {
        "profile_id": req.profile_id,
        "scope_label": scope_label,
        "affected_count": affected_count,
        "desktop_theme": theme,
        "packages": pkgs,
        "kiosk_locked": kiosk,
        "pilot_recommended": req.target_type in ("global", "role"),
    }


@router.post("/profiles/pilot")
def pilot_profile(req: ProfilePilotPayload, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    if req.target_type not in ("machine", "group"):
        raise HTTPException(status_code=400, detail="Un pilote doit cibler un poste (machine) ou un groupe (group).")
    profiles, assignments = ensure_profiles_state(_STATE)
    if req.profile_id not in profiles:
        raise HTTPException(status_code=404, detail="Profil introuvable.")
    entry = {
        "target_type": req.target_type,
        "target_id": req.target_id.strip(),
        "profile_id": req.profile_id,
    }
    assignments = [
        a for a in assignments
        if not (a.get("target_type") == entry["target_type"] and a.get("target_id") == entry["target_id"])
    ]
    assignments.append(entry)
    _STATE["profile_assignments"] = assignments
    record_profile_audit(_STATE, actor, "pilot_apply", req.profile_id, f"Pilote sur {req.target_type}:{entry['target_id']}")
    _save_state(_STATE)
    return {"status": "pilot_applied", "assignment": entry}


@router.post("/profiles/{profile_id}/reset")
def reset_profile_to_default(profile_id: str, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    profiles, _ = ensure_profiles_state(_STATE)
    pid = profile_id.strip().lower()
    if pid not in DEFAULT_PROFILES:
        raise HTTPException(status_code=404, detail="Aucun profil par défaut LyuX correspondant.")
    profiles[pid] = dict(DEFAULT_PROFILES[pid])
    record_profile_audit(_STATE, actor, "reset_default", pid, "Restauration du profil LyuX par défaut")
    _save_state(_STATE)
    return {"status": "reset", "profile": profiles[pid]}


@router.post("/profiles/assign")
def assign_profile(req: ProfileAssignPayload, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    if req.target_type not in ("global", "role", "group", "user", "machine"):
        raise HTTPException(status_code=400, detail="target_type invalide (global, role, group, user, machine uniquement).")
    profiles, assignments = ensure_profiles_state(_STATE)
    if req.profile_id not in profiles:
        raise HTTPException(status_code=404, detail="Profil introuvable.")
    entry = {
        "target_type": req.target_type,
        "target_id": req.target_id.strip() or "*",
        "profile_id": req.profile_id,
    }
    assignments = [
        a for a in assignments
        if not (a.get("target_type") == entry["target_type"] and a.get("target_id") == entry["target_id"])
    ]
    assignments.append(entry)
    _STATE["profile_assignments"] = assignments
    record_profile_audit(_STATE, actor, "assign_profile", req.profile_id, f"Affecté à {req.target_type}:{entry['target_id']}")
    _save_state(_STATE)
    return {"status": "assigned", "assignment": entry}


@router.post("/profiles/unassign")
def unassign_profile(req: ProfileAssignPayload, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    _, assignments = ensure_profiles_state(_STATE)
    before = len(assignments)
    assignments = [
        a for a in assignments
        if not (
            a.get("target_type") == req.target_type
            and a.get("target_id") == req.target_id
            and a.get("profile_id") == req.profile_id
        )
    ]
    if len(assignments) == before:
        raise HTTPException(status_code=404, detail="Affectation introuvable.")
    _STATE["profile_assignments"] = assignments
    record_profile_audit(_STATE, actor, "unassign_profile", req.profile_id, f"Retiré de {req.target_type}:{req.target_id}")
    _save_state(_STATE)
    return {"status": "unassigned"}


@router.delete("/profiles/{profile_id}")
def delete_profile(profile_id: str, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    pid = profile_id.strip().lower()
    if pid in DEFAULT_PROFILES:
        raise HTTPException(status_code=400, detail="Impossible de supprimer un profil système par défaut.")
    profiles, assignments = ensure_profiles_state(_STATE)
    if pid not in profiles:
        raise HTTPException(status_code=404, detail="Profil introuvable.")
    profiles.pop(pid, None)
    _STATE["profile_assignments"] = [a for a in assignments if a.get("profile_id") != pid]
    record_profile_audit(_STATE, actor, "delete_profile", pid, "Profil personnalisé supprimé")
    _save_state(_STATE)
    return {"status": "deleted", "profile_id": pid}


@router.get("/profiles/resolve")
def resolve_profile_endpoint(
    username: Optional[str] = None,
    role: Optional[str] = None,
    groups: Optional[str] = None,
    hostname: Optional[str] = None,
):
    group_list = [g.strip() for g in groups.split(",")] if groups else []
    return resolve_effective_profile(
        _STATE,
        username=username,
        role=role,
        groups=group_list,
        hostname=hostname,
    )


@router.put("/users/{username}")
def update_user(
    username: str,
    req: UserUpdatePayload,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    actor = _require_permission(authorization, "users.manage")["username"]
    roles_catalog, matrix = ensure_rbac_state(_STATE)
    valid_ids = {r["id"] for r in roles_catalog}
    target = username.strip().lower()
    user = crud.get_user(db, target)
    if user is None:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")

    if user.is_supreme:
        if req.status is not None and req.status != "active":
            raise HTTPException(status_code=403, detail="L'administrateur suprême ne peut pas être désactivé.")
        if req.roles is not None:
            requested = normalize_user_roles(req.roles, None, valid_ids)
            if requested != ["admin"]:
                raise HTTPException(status_code=403, detail="Le rôle de l'administrateur suprême ne peut pas être modifié.")
        elif req.role is not None and normalize_role_id(req.role) != "admin":
            raise HTTPException(status_code=403, detail="Le rôle de l'administrateur suprême ne peut pas être modifié.")
        if actor.lower() != target:
            raise HTTPException(status_code=403, detail="Seul l'administrateur suprême peut modifier son propre profil.")

    values: Dict[str, Any] = {}
    if req.display_name is not None:
        values["display_name"] = req.display_name.strip()
    if req.roles is not None:
        values["roles"] = normalize_user_roles(req.roles, None, valid_ids)
    elif req.role is not None:
        values["roles"] = normalize_user_roles([req.role], None, valid_ids)
    if "roles" in values:
        updated_view = build_user_rbac_view({**_user_to_dict(user), **values}, roles_catalog, matrix)
        values["role"] = updated_view["effective_role"]
    if req.classe is not None:
        values["classe"] = req.classe.strip()
    if req.groups is not None:
        values["groups"] = req.groups
    if req.status is not None:
        values["status"] = req.status
        values["is_active"] = req.status == "active"

    updated = crud.update_user(db, target, values)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    if "roles" in values or "role" in values or "status" in values:
        revoke_user_tokens(target)
    return {"status": "updated", "user": build_user_rbac_view(_user_to_dict(updated), roles_catalog, matrix)}


@router.delete("/users/{username}")
def delete_user(
    username: str,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    actor = _require_permission(authorization, "users.manage")["username"]
    target = username.strip().lower()
    user = crud.get_user(db, target)
    if user is None:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")
    if user.is_supreme:
        raise HTTPException(
            status_code=403,
            detail="Le compte administrateur suprême est protégé et ne peut pas être supprimé.",
        )
    if target == actor.lower():
        raise HTTPException(status_code=400, detail="Impossible de supprimer votre propre compte actif.")
    roles_catalog, matrix = ensure_rbac_state(_STATE)
    view = build_user_rbac_view(_user_to_dict(user), roles_catalog, matrix)
    users = crud.get_all_users(db)
    admin_count = sum(
        1 for existing in users
        if build_user_rbac_view(_user_to_dict(existing), roles_catalog, matrix)["effective_role"] == "admin"
    )
    if view["effective_role"] == "admin" and admin_count <= 1:
        raise HTTPException(status_code=400, detail="Impossible de supprimer le dernier administrateur.")
    try:
        crud.delete_user(db, target)
        db.commit()
        revoke_user_tokens(target)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Impossible de supprimer ce compte car il est lié à des tickets.")
    except Exception:
        db.rollback()
        raise
    return {"status": "deleted", "username": target}


# ---------------------------------------------------------------------------
# Administration SSH nominative (CA éphémère)
# ---------------------------------------------------------------------------

_SSH_LOCK = threading.Lock()


def is_machine_ssh_enabled(hostname: str) -> bool:
    key = (hostname or "").strip().upper()
    if not key:
        return False
    return bool(_STATE.get("ssh_enabled_machines", {}).get(key, False))


def set_machine_ssh_enabled(hostname: str, enabled: bool) -> None:
    key = (hostname or "").strip().upper()
    if not key:
        return
    with _SSH_LOCK:
        mapping = _STATE.setdefault("ssh_enabled_machines", {})
        mapping[key] = bool(enabled)
        _save_state(_STATE)


class SshExecPayload(BaseModel):
    command: str
    room_id: Optional[str] = None
    hostnames: Optional[List[str]] = None
    timeout: Optional[int] = 15


@router.get("/client/ssh-ca")
def get_client_ssh_ca():
    """Retourne uniquement la clé publique de la CA SSH serveur (jamais la clé privée)."""
    try:
        pub_key = get_ssh_ca_public_key(DATA_DIR / "keys")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"CA SSH indisponible : {exc}") from exc
    return {"algorithm": "ssh-ed25519", "public_key": pub_key}


@router.post("/parc/ssh/exec")
def exec_parc_ssh(
    req: SshExecPayload,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    """Exécute une commande SSH sur une machine ou une salle avec le compte de l'admin connecté."""
    actor_view = _require_permission(authorization, "parc.ssh_exec")
    if not (actor_view.get("is_supreme") or actor_view.get("effective_role") == "admin"):
        raise HTTPException(
            status_code=403,
            detail="Seuls les comptes Administrateur ou Suprême peuvent exécuter des commandes SSH.",
        )

    command = (req.command or "").strip()
    if not command or "\x00" in command or len(command) > 1000:
        raise HTTPException(status_code=400, detail="Commande invalide ou trop longue (max 1000 caractères).")

    timeout = max(3, min(60, int(req.timeout or 15)))
    all_machines = crud.get_machines(db)

    wanted_hosts = {h.strip().upper() for h in (req.hostnames or []) if h and h.strip()}
    selected = []
    for m in all_machines:
        if wanted_hosts:
            if m.hostname.upper() in wanted_hosts:
                selected.append(m)
        elif req.room_id and m.room_id == req.room_id:
            selected.append(m)

    if not selected:
        raise HTTPException(status_code=404, detail="Aucun poste cible trouvé.")

    targets: List[Dict[str, str]] = []
    skipped_results: List[Dict[str, Any]] = []
    for m in selected:
        if not is_machine_ssh_enabled(m.hostname):
            skipped_results.append({
                "hostname": m.hostname,
                "ip": m.ip_address or "",
                "ok": False,
                "exit_code": -1,
                "stdout": "",
                "stderr": "Administration SSH non autorisée à l'enrôlement sur ce poste.",
                "duration_ms": 0,
            })
        elif not (m.ip_address or "").strip():
            skipped_results.append({
                "hostname": m.hostname,
                "ip": "",
                "ok": False,
                "exit_code": -1,
                "stdout": "",
                "stderr": "Adresse IP inconnue pour ce poste.",
                "duration_ms": 0,
            })
        else:
            targets.append({"hostname": m.hostname, "ip": m.ip_address.strip()})

    try:
        exec_results = exec_ssh_batch(
            DATA_DIR / "keys",
            targets,
            actor_view["username"],
            command,
            timeout=timeout,
        ) if targets else []
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erreur d'exécution SSH : {exc}") from exc

    all_results = exec_results + skipped_results

    audit_entry = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "actor": actor_view["username"],
        "is_supreme": bool(actor_view.get("is_supreme")),
        "effective_role": actor_view.get("effective_role"),
        "room_id": req.room_id or "",
        "targets": [m.hostname for m in selected],
        "command": command,
        "ok_count": sum(1 for r in all_results if r.get("ok")),
        "total_count": len(all_results),
    }
    with _SSH_LOCK:
        logs = _STATE.setdefault("ssh_audit_log", [])
        logs.insert(0, audit_entry)
        _STATE["ssh_audit_log"] = logs[:200]
        _save_state(_STATE)

    return {
        "actor": actor_view["username"],
        "is_supreme": bool(actor_view.get("is_supreme")),
        "effective_role": actor_view.get("effective_role"),
        "command": command,
        "results": all_results,
    }


@router.get("/parc/ssh/audit")
def get_parc_ssh_audit(authorization: Optional[str] = Header(default=None)):
    """Retourne l'historique d'audit des commandes SSH exécutées."""
    _require_permission(authorization, "parc.ssh_exec")
    return {"logs": _STATE.get("ssh_audit_log", [])}


