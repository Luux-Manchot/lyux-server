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

router = APIRouter(tags=["rollover"])

class RolloverRequest(BaseModel):
    school_year: str
    archive_terminales: bool = True
    promote_students: bool = True

@router.post("/api/v1/rollover/simulate")
def simulate_rollover(req: RolloverRequest, db: Session = Depends(get_db)):
    promoted = []
    archived = []
    users = get_all_users(db)
    for u in users:
        if u.role == "eleve":
            cls = u.classe or ""
            if "TERM" in cls.upper() or "TG" in cls.upper():
                archived.append({"username": u.username, "name": u.display_name, "classe": cls, "action": "Archivage (Sortant)"})
            elif "1G" in cls.upper() or "1ERE" in cls.upper():
                promoted.append({"username": u.username, "name": u.display_name, "from": cls, "to": "TG1", "action": "Promotion en Terminale"})
            elif "2NDE" in cls.upper():
                promoted.append({"username": u.username, "name": u.display_name, "from": cls, "to": "1G1", "action": "Promotion en Première"})
    return {
        "success": True,
        "school_year": req.school_year,
        "summary": {
            "promoted_count": len(promoted),
            "archived_count": len(archived),
            "total_students": sum(1 for u in users if u.role == "eleve")
        },
        "promoted": promoted,
        "archived": archived
    }

@router.post("/api/v1/rollover/apply")
def apply_rollover(req: RolloverRequest, db: Session = Depends(get_db)):
    count_promoted = 0
    count_archived = 0
    for user in get_all_users(db):
        if user.role == "eleve":
            cls = user.classe or ""
            if "TERM" in cls.upper() or "TG" in cls.upper():
                update_db_user(db, user.username, {"classe": "Anciens Élèves (Archivés)", "subgroup": "Sortant"})
                count_archived += 1
            elif "1G" in cls.upper() or "1ERE" in cls.upper():
                update_db_user(db, user.username, {"classe": "TG1"})
                count_promoted += 1
            elif "2NDE" in cls.upper():
                update_db_user(db, user.username, {"classe": "1G1"})
                count_promoted += 1
    db.commit()
    return {"success": True, "message": f"Bascule {req.school_year} appliquée avec succès ({count_promoted} promus, {count_archived} archivés)."}
