import datetime
import html
import json
import logging
import os
import random
import secrets
import string
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from config import settings
from crud import (
    create_otp,
    create_ticket as create_db_ticket,
    create_user as create_db_user,
    delete_machine,
    enroll_machine,
    find_machine_by_identity,
    get_all_users,
    get_machine,
    get_machines,
    get_otp,
    get_tickets,
    get_user,
    log_action,
    update_machine,
    update_user as update_db_user,
    validate_otp,
)
from database import get_db
from models import (
    MachineEnrollmentRequest,
    MachineEnrollmentResponse,
    OtpGenerationRequest,
    OtpGenerationResponse,
    TicketCreationRequest,
    TicketCreationResponse,
)
from security import hash_password, verify_password

logger = logging.getLogger("lyux.api")

def is_fresh_install() -> bool:
    """Retourne True lorsque le serveur démarre en mode installation vierge (sans données démo)."""
    return os.getenv("LYUX_FRESH_INSTALL", "").strip().lower() in ("1", "true", "yes", "on")


def machine_record_to_dict(machine) -> Dict[str, Any]:
    try:
        from admin_routes import is_machine_ssh_enabled
        ssh_on = is_machine_ssh_enabled(machine.hostname)
    except Exception as exc:
        logger.warning("Impossible de vérifier l'état SSH pour %s : %s", machine.hostname, exc)
        ssh_on = False
    return {
        "hostname": machine.hostname,
        "client_id": machine.client_id or "",
        "room": machine.room_id,
        "room_id": machine.room_id,
        "building_id": machine.building_id,
        "ip": machine.ip_address,
        "ip_address": machine.ip_address,
        "mac": machine.mac_address or "",
        "mac_address": machine.mac_address or "",
        "serial_number": machine.serial_number,
        "user": machine.logged_in_user or "Session Libre",
        "role": machine.role,
        "profile_id": machine.profile_id,
        "locked": machine.locked,
        "status": machine.status,
        "cpu_info": machine.cpu_info,
        "ram_mb": machine.ram_mb,
        "is_teacher_pc": machine.is_teacher_pc,
        "ssh_enabled": ssh_on,
        "enrolled_at": machine.enrolled_at.isoformat() if machine.enrolled_at else None,
        "last_seen": machine.last_seen.isoformat() if machine.last_seen else None,
    }

CLASSES_CATALOG = {
    "1G1": {
        "id": "1G1",
        "name": "Première Générale 1",
        "level": "1ère",
        "room_default": "B204",
        "subgroups": ["Groupe A (TP)", "Groupe B (TP)", "Spécialité NSI"],
        "teachers": ["thomas.durand"],
        "students_count": 24,
        "samba_share": "/srv/samba/classes/1G1"
    },
    "1G2": {
        "id": "1G2",
        "name": "Première Générale 2 (Sciences)",
        "level": "1ère",
        "room_default": "S102",
        "subgroups": ["Groupe Physique", "Groupe SVT"],
        "teachers": ["sophie.leroy"],
        "students_count": 22,
        "samba_share": "/srv/samba/classes/1G2"
    },
    "TG1": {
        "id": "TG1",
        "name": "Terminale Générale 1",
        "level": "Terminale",
        "room_default": "B204",
        "subgroups": ["Spécialité NSI", "Spécialité Maths"],
        "teachers": ["thomas.durand"],
        "students_count": 28,
        "samba_share": "/srv/samba/classes/TG1",
    },
    "2NDE3": {
        "id": "2NDE3",
        "name": "Seconde 3",
        "level": "2nde",
        "room_default": "B204",
        "subgroups": ["Groupe 1 (SNT)", "Groupe 2 (SNT)"],
        "teachers": ["thomas.durand", "sophie.leroy"],
        "students_count": 32,
        "samba_share": "/srv/samba/classes/2NDE3",
    },
}
BUILDINGS_CATALOG = {
    "BAT-A": {"id": "BAT-A", "name": "Bâtiment A", "description": ""},
    "BAT-B": {"id": "BAT-B", "name": "Bâtiment B", "description": ""},
    "BAT-C": {"id": "BAT-C", "name": "Bâtiment C", "description": ""},
    "BAT-D": {"id": "BAT-D", "name": "Bâtiment D", "description": ""},
    "BAT-E": {"id": "BAT-E", "name": "Bâtiment E", "description": ""},
    "BAT-F": {"id": "BAT-F", "name": "Bâtiment F", "description": ""},
    "BAT-G": {"id": "BAT-G", "name": "Bâtiment G", "description": ""},
}

ROOM_CATALOG = {
    "C14": {
        "id": "C14",
        "name": "C14",
        "building_id": "BAT-C",
        "profile": "nsi",
        "capacity": 24,
        "teacher": ""
    },
    "C12": {
        "id": "C12",
        "name": "C12",
        "building_id": "BAT-C",
        "profile": "standard",
        "capacity": 24,
        "teacher": ""
    },
    "B204": {
        "id": "B204",
        "name": "B204",
        "building_id": "BAT-B",
        "profile": "standard",
        "capacity": 24,
        "teacher": ""
    },
    "S102": {
        "id": "S102",
        "name": "S102",
        "building_id": "BAT-B",
        "profile": "standard",
        "capacity": 24,
        "teacher": ""
    }
}

RECENT_TICKETS: List[Dict[str, Any]] = []

if is_fresh_install():
    CLASSES_CATALOG.clear()
    BUILDINGS_CATALOG.clear()
    ROOM_CATALOG.clear()

SYSTEM_SETTINGS = {
    "enrollment_enabled": True,
    "lyux_version": "1.0.0",
    "lyux_build": "20261122",
    "github_repo": "FlowCreativeStudio/OperationManchot",
    "github_branch": "main",
    "last_update_check": "2026-11-22T13:00:00Z",
    "update_available": False,
    "latest_version": "1.0.0",
    "auto_update_clients": True,
    "apt_cache_enabled": True,
    "nas_sync_enabled": True,
    "nas_share_path": "/srv/samba/homes",
    "desktop_profile_enabled": True,
}

CLIENT_VERSIONS: Dict[str, Dict[str, Any]] = {
    "LyuX-C14-PC01": {
        "hostname": "LyuX-C14-PC01",
        "building": "C",
        "room": "C14",
        "version": "1.0.0",
        "build": "20261122",
        "last_seen": "2026-11-22T13:05:00Z",
        "status": "up_to_date"
    }
}
APPS_CATALOG: Dict[str, Dict[str, Any]] = {}
CLIENT_STORAGE_REPORTS: List[Dict[str, Any]] = []
INVENTORY_FLEET = [] if is_fresh_install() else [
    {"id": "1", "hostname": "LyuX-C14-PC01", "ip": "192.168.10.13", "mac": "08:00:27:f0:45:15", "building": "C", "room": "C14", "version": "1.0.0", "build": "20261122", "auto_update": True},
    {"id": "2", "hostname": "LyuX-C14-PC02", "ip": "192.168.10.14", "mac": "08:00:27:f0:45:16", "building": "C", "room": "C14", "version": "1.0.0", "build": "20261122", "auto_update": True},
    {"id": "3", "hostname": "C14-PC03", "ip": "192.168.10.15", "mac": "f8:09:d2:06:5e:06", "building": "C", "room": "C14", "version": "0.9.8", "build": "20261015", "auto_update": False},
    {"id": "4", "hostname": "LyuX-C12-PC01", "ip": "192.168.10.20", "mac": "08:00:27:a1:b2:c3", "building": "C", "room": "C12", "version": "1.0.0", "build": "20261122", "auto_update": True},
    {"id": "5", "hostname": "C12-PC02", "ip": "192.168.10.55", "mac": "08:00:27:d3:db:c3", "building": "C", "room": "C12", "version": "1.0.0", "build": "20261122", "auto_update": True},
    {"id": "6", "hostname": "B204-PC01", "ip": "192.168.10.30", "mac": "08:00:27:c4:d5:e6", "building": "B", "room": "B204", "version": "1.0.0", "build": "20261122", "auto_update": True},
    {"id": "7", "hostname": "S102-PC01", "ip": "192.168.10.40", "mac": "08:00:27:f7:e8:d9", "building": "S", "room": "S102", "version": "0.9.5", "build": "20260901", "auto_update": True}
]
from fastapi.responses import HTMLResponse, PlainTextResponse, JSONResponse, RedirectResponse, Response
from release_registry import ReleaseRegistry
from apt_repo import SignedAptRepository

RELEASE_REGISTRY = ReleaseRegistry()
APT_REPOSITORY = SignedAptRepository(key_manager=RELEASE_REGISTRY.key_manager)
CLIENT_PROFILE_REPORTS: Dict[str, Dict[str, Any]] = {}

ADMIN_STATE_PATH = Path(os.environ.get("LYUX_ADMIN_STATE", "/var/lib/lyux/admin_state.json"))


def _load_admin_state() -> Dict[str, Any]:
    if ADMIN_STATE_PATH.exists():
        try:
            return json.loads(ADMIN_STATE_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    return {}


def _save_admin_state(state: Dict[str, Any]) -> None:
    ADMIN_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    ADMIN_STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

