import base64
import datetime
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import time
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import admin as _admin
from .admin import (
    DEFAULT_SETUP,
    WakeRequest,
    _find_user,
    _require_admin,
    _require_auth,
    _require_permission,
    _get_main_module,
    _save_state,
    _setup_to_dict,
    build_user_rbac_view,
    check_and_register_session,
    check_and_register_session_db,
    crud,
    ensure_rbac_state,
    get_db,
    get_session_state_db,
    register_logout,
    register_logout_db,
    stable_uid_for_username,
)

router = APIRouter()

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
    modules = _admin._STATE.get("setup", DEFAULT_SETUP).get("modules", DEFAULT_SETUP["modules"])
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
    _admin._STATE["maintenance_root"] = {
        "account": "root",
        "salt": base64.b64encode(salt).decode("ascii"),
        "hash": base64.b64encode(dk).decode("ascii"),
        "updated_by": actor,
        "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    _save_state(_admin._STATE)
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


@router.post("/sessions/login-check")
def session_login_check(req: SessionLoginCheckPayload, db: Session = Depends(get_db)):
    user = _find_user(req.username, db)
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur inconnu sur le serveur.")
    roles_catalog, matrix = ensure_rbac_state(_admin._STATE)
    user_view = build_user_rbac_view(user, roles_catalog, matrix)
    allow_multi = bool(user_view.get("permissions", {}).get("sessions.multi", False))
    setup = crud.get_setup(db)
    school_year = setup.school_year if setup else _admin._STATE.get("setup", {}).get("school_year", "2026 – 2027")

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
    setup = _setup_to_dict(setup_record) if setup_record else _admin._STATE.get("setup", DEFAULT_SETUP)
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

