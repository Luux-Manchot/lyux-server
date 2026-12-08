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

router = APIRouter(tags=["users"])

class CreateUserRequest(BaseModel):
    username: str
    first_name: str
    last_name: str
    role: str
    classe: Optional[str] = ""
    subgroup: Optional[str] = ""
    classes_assigned: Optional[List[str]] = []
    password: Optional[str] = None

class CsvImportRequest(BaseModel):
    csv_content: str
    dry_run: bool = False

class ChangeStudentClassRequest(BaseModel):
    username: str
    new_classe: str
    new_subgroup: Optional[str] = "-"


@router.post("/api/v1/users/create")
def create_user_endpoint(
    req: CreateUserRequest,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    from admin_routes import _require_permission
    _require_permission(authorization, "users.manage")
    from sessions import ensure_nas_user_home, validate_system_username
    try:
        uname = validate_system_username(req.username)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if get_user(db, uname):
        raise HTTPException(status_code=400, detail="Nom d'utilisateur déjà existant")
    from admin_routes import _STATE
    from rbac import build_user_rbac_view, ensure_rbac_state, normalize_user_roles
    roles_catalog, matrix = ensure_rbac_state(_STATE)
    valid_ids = {r["id"] for r in roles_catalog}
    raw_roles = getattr(req, "roles", None)
    user_roles = normalize_user_roles(raw_roles, req.role, valid_ids)
    raw_password = req.password.strip() if req.password and req.password.strip() else secrets.token_urlsafe(24)
    new_user_data = {
        "username": uname,
        "display_name": f"{req.first_name.capitalize()} {req.last_name.upper()}",
        "role": user_roles[0],
        "roles": user_roles,
        "classe": req.classe or "Sans affectation",
        "subgroup": req.subgroup or "-",
        "room": "B204",
        "status": "active",
        "is_active": True,
        "password_hash": hash_password(raw_password),
    }
    view = build_user_rbac_view(new_user_data, roles_catalog, matrix)
    new_user_data["role"] = view["effective_role"]
    try:
        record = create_db_user(db, new_user_data)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Nom d'utilisateur déjà existant")
    except Exception:
        db.rollback()
        raise
    new_user = {
        **{key: value for key, value in new_user_data.items() if key != "password_hash"},
        "app": "Thonny IDE" if "eleve" in user_roles and len(user_roles) == 1 else "Veyon Master",
    }
    if req.classe and req.classe.upper() in CLASSES_CATALOG and record.role == "eleve":
        CLASSES_CATALOG[req.classe.upper()]["students_count"] += 1
    from sessions import ensure_nas_user_home
    ensure_nas_user_home(uname, raw_password)
    return {
        "success": True,
        "initial_password": raw_password,
        "user": {**new_user, "password": raw_password, **view},
    }

@router.post("/api/v1/users/import-csv")
def import_csv_endpoint(
    req: CsvImportRequest,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    import csv
    import io
    import re
    import unicodedata
    from admin_routes import _require_permission
    from sessions import validate_system_username

    _require_permission(authorization, "users.manage")

    def _norm_key(k: str) -> str:
        s = unicodedata.normalize("NFKD", (k or "").strip().lstrip("\ufeff").lower())
        return "".join(ch for ch in s if not unicodedata.combining(ch))

    def _clean_slug(v: str) -> str:
        s = unicodedata.normalize("NFKD", (v or "").strip().lower())
        s = "".join(ch for ch in s if not unicodedata.combining(ch))
        return re.sub(r"[^a-z0-9._-]+", "-", s).strip("-.")

    raw_text = (req.csv_content or "").lstrip("\ufeff").strip()
    if not raw_text:
        return {"success": True, "count": 0, "imported": [], "dry_run": req.dry_run}

    first_line = raw_text.splitlines()[0]
    delimiter = ";" if first_line.count(";") >= first_line.count(",") and ";" in first_line else ","
    f = io.StringIO(raw_text)
    reader = csv.DictReader(f, delimiter=delimiter)
    imported = []
    for raw_row in reader:
        row = {_norm_key(k): (v or "").strip() for k, v in raw_row.items() if k is not None}
        nom = row.get("nom") or row.get("nom de famille") or ""
        prenom = row.get("prenom") or row.get("prenoms") or ""
        role_raw = (row.get("role") or row.get("profil") or row.get("fonction") or "eleve").lower()
        if "prof" in role_raw or "enseign" in role_raw:
            role = "enseignant"
        elif "vie" in role_raw:
            role = "viesco"
        elif "admin" in role_raw or "tech" in role_raw:
            role = "technicien"
        else:
            role = role_raw or "eleve"
        classe = (row.get("classe") or row.get("division") or "1G1").upper()
        subgroup = row.get("sous_groupe") or row.get("subgroup") or row.get("groupe") or "Groupe A"
        if not nom or not prenom:
            continue
        candidate_uname = f"{_clean_slug(prenom)}.{_clean_slug(nom)}"
        try:
            uname = validate_system_username(candidate_uname)
        except ValueError:
            continue
        raw_password = secrets.token_urlsafe(16)
        user = {
            "username": uname,
            "display_name": f"{prenom.capitalize()} {nom.upper()}",
            "role": role,
            "classe": classe,
            "subgroup": subgroup,
            "password": raw_password,
            "initial_password": raw_password,
            "room": "B204",
            "app": "Thonny IDE" if role == "eleve" else "Veyon Master",
        }
        imported.append(user)
        if not req.dry_run:
            if get_user(db, uname) is None:
                try:
                    create_db_user(db, {
                        **{key: value for key, value in user.items() if key not in {"password", "initial_password", "app"}},
                        "is_active": True,
                        "password_hash": hash_password(raw_password),
                    })
                except IntegrityError:
                    db.rollback()
                    continue
            if classe not in CLASSES_CATALOG:
                CLASSES_CATALOG[classe] = {
                    "id": classe,
                    "name": f"Classe {classe}",
                    "level": "Auto",
                    "room_default": "B204",
                    "subgroups": [subgroup] if subgroup else ["Groupe A"],
                    "teachers": [],
                    "students_count": 0,
                    "samba_share": f"/srv/samba/classes/{classe}"
                }
            if role == "eleve":
                CLASSES_CATALOG[classe]["students_count"] += 1
            if role in ["enseignant", "prof"] and uname not in CLASSES_CATALOG[classe]["teachers"]:
                CLASSES_CATALOG[classe]["teachers"].append(uname)
    if not req.dry_run:
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise
    return {"success": True, "count": len(imported), "imported": imported, "dry_run": req.dry_run}


@router.post("/api/v1/students/change-class")
def change_student_class(req: ChangeStudentClassRequest, db: Session = Depends(get_db)):
    user = get_user(db, req.username)
    if not user:
        raise HTTPException(status_code=404, detail="Élève introuvable")
    
    old_class = user.classe or ""
    update_db_user(db, req.username, {"classe": req.new_classe, "subgroup": req.new_subgroup or "-"})
    db.commit()
    
    # Update student counts in catalog
    if old_class in CLASSES_CATALOG and CLASSES_CATALOG[old_class]["students_count"] > 0:
        CLASSES_CATALOG[old_class]["students_count"] -= 1
    if req.new_classe in CLASSES_CATALOG:
        CLASSES_CATALOG[req.new_classe]["students_count"] += 1
        
    return {"success": True, "username": req.username, "old_class": old_class, "new_class": req.new_classe, "subgroup": req.new_subgroup}

@router.get("/api/v1/users")
def list_test_users(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    from admin_routes import _STATE, _require_permission
    from rbac import build_user_rbac_view, ensure_rbac_state
    _require_permission(authorization, "users.view")
    roles_catalog, matrix = ensure_rbac_state(_STATE)
    result = []
    for user in get_all_users(db):
        safe_user = {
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
        view = build_user_rbac_view(safe_user, roles_catalog, matrix)
        result.append({
            **safe_user,
            **view,
        })
    return result
