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

router = APIRouter(tags=["control"])

class LockRoomRequest(BaseModel):
    room_id: str
    action: str  # "lock", "unlock", "message"
    message_text: Optional[str] = "Consigne du professeur : attention au tableau !"

class ResetPasswordRequest(BaseModel):
    username: str
    new_password: Optional[str] = None

@router.post("/api/v1/control/lock-room")
def lock_room_control(
    req: LockRoomRequest,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    from admin_routes import _require_permission
    _require_permission(authorization, "parc.room_lock")
    count = 0
    machines = get_machines(db, room_id=None if req.room_id == "*" else req.room_id)
    for machine in machines:
        if req.room_id == "*" or machine.role == "eleve":
            if req.action in ("lock", "unlock"):
                update_machine(db, machine.hostname, {"locked": req.action == "lock"})
            count += 1
    db.commit()
    return {"success": True, "action": req.action, "affected_machines": count, "message": req.message_text}


@router.post("/api/v1/control/unlock-all")
def unlock_all_machines(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    from admin_routes import _require_permission
    actor = _require_permission(authorization, "parc.room_lock")["username"]
    count = 0
    for machine in get_machines(db):
        update_machine(db, machine.hostname, {"locked": False})
        count += 1
    for m in INVENTORY_FLEET:
        m["locked"] = False
        count += 1
    db.commit()
    return {
        "success": True,
        "action": "unlock",
        "actor": actor,
        "affected_machines": count,
        "message": f"Déverrouillage Veyon envoyé à {count} poste(s) par {actor}.",
    }

@router.post("/api/v1/control/reset-password")
def reset_password(
    req: ResetPasswordRequest,
    request: Request,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    from admin_routes import LOGIN_RATE_LIMITER, _require_permission
    from sessions import ensure_nas_user_home, validate_system_username

    client_ip = request.client.host if request.client else "unknown"
    LOGIN_RATE_LIMITER.check_allowed(client_ip, req.username)
    actor = _require_permission(authorization, "users.manage")["username"]
    try:
        target = validate_system_username(req.username)
    except ValueError as exc:
        LOGIN_RATE_LIMITER.record_failure(client_ip, req.username)
        raise HTTPException(status_code=400, detail=str(exc))
    user = get_user(db, target)
    if not user:
        LOGIN_RATE_LIMITER.record_failure(client_ip, target)
        raise HTTPException(status_code=404, detail="Utilisateur inconnu")
    if user.is_supreme and actor.lower() != target:
        raise HTTPException(
            status_code=403,
            detail="Le mot de passe de l'administrateur suprême ne peut être modifié que par lui-même.",
        )
    new_pwd = (req.new_password or "").strip() or secrets.token_urlsafe(24)
    update_db_user(db, target, {"password_hash": hash_password(new_pwd)})
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    ensure_nas_user_home(user.username, new_pwd)
    return {"success": True, "username": user.username, "new_password": new_pwd, "must_change_password": True}
