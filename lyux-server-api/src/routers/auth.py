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
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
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

from state import (
    APT_REPOSITORY, APPS_CATALOG, BUILDINGS_CATALOG, CLASSES_CATALOG,
    CLIENT_PROFILE_REPORTS, CLIENT_STORAGE_REPORTS, CLIENT_VERSIONS,
    INVENTORY_FLEET, RECENT_TICKETS, RELEASE_REGISTRY, ROOM_CATALOG,
    SYSTEM_SETTINGS, _load_admin_state, _save_admin_state,
    is_fresh_install, machine_record_to_dict,
)

router = APIRouter(tags=["auth"])

@router.get("/api/v1/auth/sync")
def get_auth_sync(authorization: Optional[str] = Header(default=None)):
    """
    Interroge l'annuaire LDAP/SSSD via `getent` (NSS/SSSD) pour les administrateurs
    authentifiés uniquement. Ne lit jamais /etc/passwd, /etc/group ou /etc/shadow.
    """
    from admin_routes import _require_permission
    _require_permission(authorization, "users.view")
    try:
        passwd: List[str] = []
        groups: List[str] = []
        import shutil
        if shutil.which("getent"):
            res_p = subprocess.run(["getent", "passwd"], capture_output=True, text=True, timeout=5)
            if res_p.returncode == 0:
                passwd = [
                    l.strip()
                    for l in res_p.stdout.splitlines()
                    if len(l.split(":")) >= 7
                    and l.split(":")[2].isdigit()
                    and int(l.split(":")[2]) >= 1000
                    and l.split(":")[0] not in ["nobody", "lyux-admin"]
                ]
            res_g = subprocess.run(["getent", "group"], capture_output=True, text=True, timeout=5)
            if res_g.returncode == 0:
                groups = [
                    l.strip()
                    for l in res_g.stdout.splitlines()
                    if len(l.split(":")) >= 3
                    and (
                        (l.split(":")[2].isdigit() and int(l.split(":")[2]) >= 1000)
                        or l.split(":")[0] in ["eleves", "enseignants", "administration", "direction", "viescolaire", "viesco"]
                    )
                ]
        return {
            "source": "sssd",
            "users": passwd,
            "groups": groups,
        }
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Erreur interne lors de l'interrogation SSSD/LDAP.")
