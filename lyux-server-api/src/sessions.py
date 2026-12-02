"""
Gestion des sessions actives, du verrouillage multi-session selon le rôle RBAC
et de l'emplacement permanent du home NAS (/srv/samba/homes/<uid>).
"""

import datetime
import hashlib
import re
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

try:
    from .crud import (
        delete_active_session,
        get_active_sessions,
        get_all_active_sessions,
        get_all_session_sync,
        get_session_sync,
        upsert_active_session,
        upsert_session_sync,
    )
except ImportError:
    from crud import (
        delete_active_session,
        get_active_sessions,
        get_all_active_sessions,
        get_all_session_sync,
        get_session_sync,
        upsert_active_session,
        upsert_session_sync,
    )

NAS_BASE = "/srv/samba"


def stable_uid_for_username(username: str) -> int:
    digest = hashlib.sha256(username.strip().lower().encode("utf-8")).digest()
    return 10000 + (int.from_bytes(digest[:4], "big") % 50000)


def get_nas_paths(username: str, classe: Optional[str], school_year: str = "2026-2027") -> Dict[str, str]:
    uid = (username or "").strip().lower()
    clean_year = (school_year or "2026-2027").replace(" ", "").replace("–", "-")
    paths = {
        "home_path": f"{NAS_BASE}/homes/{uid}",
        "common_path": f"{NAS_BASE}/commun",
        "archive_base": f"{NAS_BASE}/archives",
    }
    if classe and classe not in ("—", "-", "Sans affectation", "Toutes"):
        paths["class_path"] = f"{NAS_BASE}/classes/{clean_year}/{classe.strip().upper()}"
    return paths


def check_and_register_session(
    state: Dict[str, Any],
    *,
    username: str,
    hostname: str,
    ip: str = "",
    allow_multi_session: bool = False,
    classe: Optional[str] = None,
    school_year: str = "2026-2027",
) -> Tuple[bool, int, Dict[str, Any]]:
    uname = (username or "").strip().lower()
    host = (hostname or "").strip().upper()
    if not uname or not host:
        return False, 400, {"detail": "Nom d'utilisateur et nom de poste requis."}

    active_map: Dict[str, List[Dict[str, Any]]] = state.setdefault("active_sessions", {})
    sync_map: Dict[str, Dict[str, Any]] = state.setdefault("session_sync", {})

    current_sessions = active_map.get(uname, [])
    other_hosts = [s for s in current_sessions if s.get("hostname") != host]

    if other_hosts and not allow_multi_session:
        other = other_hosts[0]["hostname"]
        return (
            False,
            409,
            {
                "detail": f"Utilisateur déjà connecté sur le poste {other}.",
                "code": "ALREADY_LOGGED_IN",
                "active_hostname": other,
                "multi_session_allowed": False,
            },
        )

    now = datetime.datetime.now().isoformat(timespec="seconds")
    updated_sessions = [s for s in current_sessions if s.get("hostname") != host]
    updated_sessions.append({
        "hostname": host,
        "ip": ip,
        "started_at": now,
        "last_seen": now,
    })
    active_map[uname] = updated_sessions

    prev_sync = sync_map.get(uname, {})
    last_machine = prev_sync.get("last_machine")
    needs_delta_sync = bool(last_machine and last_machine != host) or not prev_sync.get("last_sync_at")

    nas_paths = get_nas_paths(uname, classe, school_year=school_year)
    return (
        True,
        200,
        {
            "allowed": True,
            "username": uname,
            "hostname": host,
            "multi_session_allowed": allow_multi_session,
            "active_sessions": updated_sessions,
            "last_machine": last_machine,
            "last_sync_at": prev_sync.get("last_sync_at"),
            "needs_delta_sync": needs_delta_sync,
            "nas": nas_paths,
        },
    )


def register_logout(
    state: Dict[str, Any],
    *,
    username: str,
    hostname: str,
    files_synced: int = 0,
) -> Dict[str, Any]:
    uname = (username or "").strip().lower()
    host = (hostname or "").strip().upper()
    active_map: Dict[str, List[Dict[str, Any]]] = state.setdefault("active_sessions", {})
    sync_map: Dict[str, Dict[str, Any]] = state.setdefault("session_sync", {})

    remaining = [s for s in active_map.get(uname, []) if s.get("hostname") != host]
    if remaining:
        active_map[uname] = remaining
    else:
        active_map.pop(uname, None)

    now = datetime.datetime.now().isoformat(timespec="seconds")
    sync_map[uname] = {
        "last_machine": host,
        "last_sync_at": now,
        "files_synced": int(files_synced),
    }
    return {
        "status": "logged_out",
        "username": uname,
        "hostname": host,
        "last_machine": host,
        "last_sync_at": now,
        "remaining_sessions": remaining,
    }


def check_and_register_session_db(
    db: Session,
    *,
    username: str,
    hostname: str,
    ip: str = "",
    allow_multi_session: bool = False,
    classe: Optional[str] = None,
    school_year: str = "2026-2027",
) -> Tuple[bool, int, Dict[str, Any]]:
    uname = (username or "").strip().lower()
    host = (hostname or "").strip().upper()
    if not uname or not host:
        return False, 400, {"detail": "Nom d'utilisateur et nom de poste requis."}

    current_sessions = get_active_sessions(db, uname)
    other_hosts = [session.hostname for session in current_sessions if session.hostname != host]
    if other_hosts and not allow_multi_session:
        other = other_hosts[0]
        return False, 409, {
            "detail": f"Utilisateur déjà connecté sur le poste {other}.",
            "code": "ALREADY_LOGGED_IN",
            "active_hostname": other,
            "multi_session_allowed": False,
        }

    now = datetime.datetime.now(datetime.timezone.utc)
    upsert_active_session(db, uname, host, ip)
    sync = get_session_sync(db, uname)
    last_machine = sync.last_machine if sync else None
    last_sync_at = sync.last_sync_at.isoformat() if sync and sync.last_sync_at else None
    updated_sessions = [
        {
            "hostname": session.hostname,
            "ip": ip if session.hostname == host else session.ip_address,
            "started_at": now.isoformat() if session.hostname == host else session.started_at.isoformat(),
            "last_seen": now.isoformat() if session.hostname == host else session.last_seen.isoformat(),
        }
        for session in current_sessions
        if session.hostname != host
    ]
    updated_sessions.append({"hostname": host, "ip": ip, "started_at": now.isoformat(), "last_seen": now.isoformat()})
    return True, 200, {
        "allowed": True,
        "username": uname,
        "hostname": host,
        "multi_session_allowed": allow_multi_session,
        "active_sessions": updated_sessions,
        "last_machine": last_machine,
        "last_sync_at": last_sync_at,
        "needs_delta_sync": bool(last_machine and last_machine != host) or not last_sync_at,
        "nas": get_nas_paths(uname, classe, school_year=school_year),
    }


def register_logout_db(
    db: Session,
    *,
    username: str,
    hostname: str,
    files_synced: int = 0,
) -> Dict[str, Any]:
    uname = (username or "").strip().lower()
    host = (hostname or "").strip().upper()
    if not uname or not host:
        return {"status": "logged_out", "username": uname, "hostname": host, "remaining_sessions": []}

    delete_active_session(db, uname, host)
    sync = upsert_session_sync(db, uname, host, files_synced)
    remaining = [
        {
            "hostname": session.hostname,
            "ip": session.ip_address,
            "started_at": session.started_at.isoformat(),
            "last_seen": session.last_seen.isoformat(),
        }
        for session in get_active_sessions(db, uname)
    ]
    return {
        "status": "logged_out",
        "username": uname,
        "hostname": host,
        "last_machine": host,
        "last_sync_at": sync.last_sync_at.isoformat() if sync.last_sync_at else None,
        "remaining_sessions": remaining,
    }


def get_session_state_db(db: Session) -> Dict[str, Any]:
    active_sessions: Dict[str, List[Dict[str, Any]]] = {}
    for session in get_all_active_sessions(db):
        active_sessions.setdefault(session.username, []).append({
            "hostname": session.hostname,
            "ip": session.ip_address,
            "started_at": session.started_at.isoformat(),
            "last_seen": session.last_seen.isoformat(),
        })
    session_sync = {
        record.username: {
            "last_machine": record.last_machine,
            "last_sync_at": record.last_sync_at.isoformat() if record.last_sync_at else None,
            "files_synced": record.files_synced,
        }
        for record in get_all_session_sync(db)
    }
    return {"active_sessions": active_sessions, "session_sync": session_sync}


_SAFE_USERNAME_RE = re.compile(r"^[a-z0-9._-]{1,64}$")


def validate_system_username(username: str) -> str:
    """Valide strictement un nom d'utilisateur avant tout appel système ou chemin NAS."""
    raw = (username or "").strip().lower()
    if (
        not raw
        or raw.startswith("-")
        or ".." in raw
        or any(ch in raw for ch in ("/", "\\", ":", "\n", "\r", "\0"))
        or not _SAFE_USERNAME_RE.match(raw)
    ):
        raise ValueError("Nom d'utilisateur invalide.")
    return raw


def ensure_nas_user_home(username: str, password: Optional[str] = None) -> Dict[str, Any]:
    """
    Crée le dossier personnel permanent /srv/samba/homes/<uid> sur le serveur NAS
    et synchronise le compte Samba local si `smbpasswd` est disponible.
    Sans effet destructif sur Windows / en test unitaire.
    """
    import os
    import subprocess
    from pathlib import Path

    uid = validate_system_username(username)

    nas_root = Path(os.getenv("LYUX_NAS_ROOT", NAS_BASE))
    homes_root = nas_root / "homes"
    home_dir = homes_root / uid
    if os.name != "posix" or not nas_root.exists():
        return {"created": False, "path": f"{NAS_BASE}/homes/{uid}", "mode": "simulated"}

    resolved_homes = homes_root.resolve()
    resolved_home = home_dir.resolve()
    if not resolved_home.is_relative_to(resolved_homes) or resolved_home == resolved_homes:
        raise ValueError("Chemin personnel hors du répertoire homes autorisé.")

    for sub in ("Documents", "Bureau", "Projets", ".config"):
        (resolved_home / sub).mkdir(parents=True, exist_ok=True)

    if password and os.geteuid() == 0:
        subprocess.run(["useradd", "-M", "-d", f"/home/{uid}", "-s", "/bin/bash", "--", uid], check=False)
        subprocess.run(["chpasswd"], input=f"{uid}:{password}\n", text=True, check=False)
        subprocess.run(["chage", "-d", "0", "--", uid], check=False)
        subprocess.run(["smbpasswd", "-a", "-s", uid], input=f"{password}\n{password}\n", text=True, check=False)
        subprocess.run(["chown", "-R", f"{uid}:{uid}", "--", str(resolved_home)], check=False)

    return {"created": True, "path": str(resolved_home), "mode": "posix"}
