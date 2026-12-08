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

router = APIRouter(tags=["reports"])

@router.post("/api/v1/tickets", response_model=TicketCreationResponse)
def create_ticket(req: TicketCreationRequest, db: Session = Depends(get_db)):
    if get_user(db, req.username) is None:
        raise HTTPException(status_code=404, detail="Utilisateur associé au ticket introuvable.")
    if get_machine(db, req.hostname) is None:
        raise HTTPException(status_code=404, detail="Poste associé au ticket introuvable.")
    ticket_id = f"GLPI-#{random.randint(1000, 9999)}"
    ticket_record = create_db_ticket(db, {
        "ticket_id": ticket_id,
        "title": req.title,
        "category": req.category,
        "description": req.description,
        "hostname": req.hostname,
        "username": req.username,
        "status": "new",
    })
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="La référence du ticket existe déjà.")
    except Exception:
        db.rollback()
        raise
    RECENT_TICKETS.insert(0, {
        "id": ticket_record.ticket_id,
        "title": ticket_record.title,
        "author": ticket_record.username,
        "status": "Nouveau",
        "time": "À l'instant",
    })
    return TicketCreationResponse(
        success=True,
        ticket_id=ticket_id,
        message="Ticket enregistré avec succès dans GLPI"
    )
