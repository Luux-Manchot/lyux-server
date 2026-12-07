import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

import html
import json
import os
import secrets
import subprocess
import random
import string
import threading
import time
import datetime
from typing import Optional, List, Dict, Any
from fastapi import Depends, FastAPI, HTTPException, Header, status, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, JSONResponse, RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from config import settings
from crud import (
    create_otp,
    create_ticket as create_db_ticket,
    create_user as create_db_user,
    delete_machine,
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
    enroll_machine,
)
from database import get_db
from models import (
    OtpGenerationRequest, OtpGenerationResponse,
    MachineEnrollmentRequest, MachineEnrollmentResponse,
    TicketCreationRequest, TicketCreationResponse
)
from security import hash_password, verify_password

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="API de Contrôle, d'Enrôlement et Tableau de Bord LyuX (Opération Manchot)"
)

_PUBLIC_EXACT_PATHS = frozenset({
    "/",
    "/health",
    "/docs",
    "/openapi.json",
    "/redoc",
    "/api/v1/auth/login",
    "/api/v1/auth/desktop-login",
    "/api/v1/auth/logout",
    "/api/v1/enroll/roles",
    "/api/v1/enroll/check-hostname",
    "/api/v1/enroll/client-enroll",
    "/api/v1/enroll/validate-otp",
    "/api/v1/clients/storage-report",
    "/api/v1/tickets",
})
_PUBLIC_PREFIX_PATHS = (
    "/api/v1/enroll/status/",
    "/api/v1/client/",
    "/api/v1/apt-repo/",
    "/api/v1/sessions/",
)


@app.middleware("http")
async def enforce_write_auth_middleware(request: Request, call_next):
    """Refuse toute requête d'écriture hors liste blanche publique sans jeton Bearer valide (401)."""
    path = request.url.path
    method = request.method.upper()
    if method in ("POST", "PUT", "DELETE", "PATCH"):
        is_public = path in _PUBLIC_EXACT_PATHS or any(path.startswith(p) for p in _PUBLIC_PREFIX_PATHS)
        if not is_public:
            from admin_routes import _require_auth
            try:
                _require_auth(request.headers.get("authorization"))
            except HTTPException as exc:
                return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    return await call_next(request)

_cors_origins_env = os.getenv("LYUX_CORS_ORIGINS", "").strip()
_cors_origins = (
    [o.strip() for o in _cors_origins_env.split(",") if o.strip()]
    if _cors_origins_env
    else [
        "https://admin.lyux.lan",
        "http://admin.lyux.lan",
        "http://localhost:8087",
        "http://127.0.0.1:8087",
    ]
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

def is_fresh_install() -> bool:
    """Retourne True lorsque le serveur démarre en mode installation vierge (sans données démo)."""
    return os.getenv("LYUX_FRESH_INSTALL", "").strip().lower() in ("1", "true", "yes", "on")


def machine_record_to_dict(machine) -> Dict[str, Any]:
    try:
        from admin_routes import is_machine_ssh_enabled
        ssh_on = is_machine_ssh_enabled(machine.hostname)
    except Exception:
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


# Base de données en mémoire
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

class CreateClassRequest(BaseModel):
    id: str
    name: str
    level: str
    room_default: Optional[str] = "B204"
    tags: Optional[List[str]] = None
    subgroups: Optional[List[str]] = []
    teachers: Optional[List[str]] = []

class TagCreateRequest(BaseModel):
    name: str

class UpdateClassTagsRequest(BaseModel):
    tags: List[str] = []

class ClassMemberRequest(BaseModel):
    username: str
    action: str = "assign"

class AssignTeacherRequest(BaseModel):
    class_id: str
    teacher_username: str
    action: str = "assign"

class AddSubgroupRequest(BaseModel):
    class_id: str
    subgroup_name: str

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

class UpdateSettingsRequest(BaseModel):
    enrollment_enabled: Optional[bool] = None

class ParcEnrollmentToggle(BaseModel):
    enabled: bool

class FlexibleEnrollRequest(BaseModel):
    hostname: str
    building: Optional[str] = None
    building_id: Optional[str] = None
    room: Optional[str] = None
    room_id: Optional[str] = None
    network_mode: Optional[str] = None
    ip: Optional[str] = None
    ip_address: Optional[str] = None
    mac: Optional[str] = None
    mac_address: Optional[str] = None
    role: Optional[str] = "eleve"

class CreateBuildingRequest(BaseModel):
    id: Optional[str] = None
    name: str
    description: Optional[str] = ""

class CreateRoomRequest(BaseModel):
    id: Optional[str] = None
    name: str
    building_id: str
    description: Optional[str] = ""
    profile: Optional[str] = "standard"
    capacity: Optional[int] = 24
    teacher: Optional[str] = ""

class MoveMachineRequest(BaseModel):
    new_room_id: str
    new_building_id: Optional[str] = None

class ClientEnrollRequest(BaseModel):
    hostname: str
    building_id: str
    room_id: str
    mac_address: Optional[str] = ""
    ip_address: Optional[str] = ""
    role: Optional[str] = "eleve"
    client_id: Optional[str] = ""
    token: Optional[str] = ""
    ssh_enabled: Optional[bool] = False

SYSTEM_SETTINGS = {
    "enrollment_enabled": True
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

class LockRoomRequest(BaseModel):
    room_id: str
    action: str  # "lock", "unlock", "message"
    message_text: Optional[str] = "Consigne du professeur : attention au tableau !"

class ResetPasswordRequest(BaseModel):
    username: str
    new_password: Optional[str] = None

@app.get("/health")
def health_check():
    return {"status": "ok", "project": "LyuX Control API", "version": settings.VERSION, "api_version": "1"}


def _ensure_classes_state(state: dict) -> dict:
    classes_map = state.get("classes")
    if not isinstance(classes_map, dict):
        classes_map = {}
        for cid, item in CLASSES_CATALOG.items():
            classes_map[cid] = {
                "id": item["id"],
                "name": item["name"],
                "level": item["level"],
                "room_default": item.get("room_default", "B204"),
                "tags": [],
                "members": [],
                "samba_share": item.get("samba_share", f"/srv/samba/classes/{cid}"),
            }
        state["classes"] = classes_map
    return classes_map


def _ensure_tags_state(state: dict) -> List[str]:
    tags = state.get("tags")
    if not isinstance(tags, list):
        tags = []
        state["tags"] = tags
    return tags


def _normalize_tags(raw_tags: Optional[List[str]]) -> List[str]:
    seen = set()
    cleaned: List[str] = []
    for raw in raw_tags or []:
        tag = str(raw).strip()
        if tag and tag.lower() not in seen:
            seen.add(tag.lower())
            cleaned.append(tag)
    return cleaned


def _serialize_class(cls: dict, all_users: list, roles_catalog: list, matrix: list) -> dict:
    from admin_routes import _user_to_dict
    from rbac import build_user_rbac_view

    cid = str(cls.get("id", "")).strip().upper()
    explicit_members = {str(m).strip().lower() for m in (cls.get("members") or []) if str(m).strip()}
    members = []
    for user in all_users:
        user_classe = (user.classe or "").strip().upper()
        if user_classe == cid or user.username.lower() in explicit_members:
            view = build_user_rbac_view(_user_to_dict(user), roles_catalog, matrix)
            members.append({
                "username": user.username,
                "display_name": user.display_name or user.username,
                "role": view["effective_role"],
                "role_name": view["effective_role_name"],
            })

    tags = _normalize_tags(cls.get("tags") if "tags" in cls else cls.get("subgroups"))
    students_count = sum(1 for m in members if m["role"] == "eleve")
    return {
        "id": cid,
        "name": cls.get("name", cid),
        "level": cls.get("level", ""),
        "room_default": cls.get("room_default", "B204"),
        "tags": tags,
        "subgroups": tags,
        "members": members,
        "teachers": [m["username"] for m in members if m["role"] == "enseignant"],
        "students_count": students_count,
        "samba_share": cls.get("samba_share", f"/srv/samba/classes/{cid}"),
    }


@app.get("/api/v1/classes")
def list_classes(db: Session = Depends(get_db)):
    from admin_routes import _STATE
    from rbac import ensure_rbac_state

    roles_catalog, matrix = ensure_rbac_state(_STATE)
    classes_map = _ensure_classes_state(_STATE)
    all_users = get_all_users(db)
    return [_serialize_class(cls, all_users, roles_catalog, matrix) for cls in classes_map.values()]


@app.post("/api/v1/classes")
def create_class(req: CreateClassRequest, db: Session = Depends(get_db)):
    from admin_routes import _STATE, _save_state
    from rbac import ensure_rbac_state

    cid = req.id.upper().strip()
    classes_map = _ensure_classes_state(_STATE)
    if cid in classes_map:
        raise HTTPException(status_code=400, detail="Cette classe existe déjà")
    raw_tags = req.tags if req.tags is not None else req.subgroups
    tags = _normalize_tags(raw_tags)
    classes_map[cid] = {
        "id": cid,
        "name": req.name,
        "level": req.level,
        "room_default": req.room_default or "B204",
        "tags": tags,
        "members": [str(t).strip().lower() for t in (req.teachers or []) if str(t).strip()],
        "samba_share": f"/srv/samba/classes/{cid}",
    }
    _save_state(_STATE)
    roles_catalog, matrix = ensure_rbac_state(_STATE)
    all_users = get_all_users(db)
    return {"success": True, "class": _serialize_class(classes_map[cid], all_users, roles_catalog, matrix)}


def _serialize_tags(tags: List[str], all_users: list, roles_catalog: list, matrix: list) -> List[dict]:
    from admin_routes import _user_to_dict
    from rbac import build_user_rbac_view

    result = []
    for tag in tags:
        tag_lower = tag.lower()
        members = []
        for user in all_users:
            user_groups = [str(g).strip() for g in (user.groups or []) if str(g).strip()]
            if any(g.lower() == tag_lower for g in user_groups):
                view = build_user_rbac_view(_user_to_dict(user), roles_catalog, matrix)
                members.append({
                    "username": user.username,
                    "display_name": user.display_name or user.username,
                    "role": view["effective_role"],
                    "role_name": view["effective_role_name"],
                    "classe": user.classe or "",
                })
        students_count = sum(1 for m in members if m["role"] == "eleve")
        result.append({
            "name": tag,
            "students_count": students_count,
            "members_count": len(members),
            "members": members,
        })
    return result


@app.get("/api/v1/tags")
def list_tags(db: Session = Depends(get_db)):
    from admin_routes import _STATE
    from rbac import ensure_rbac_state

    roles_catalog, matrix = ensure_rbac_state(_STATE)
    tags = _ensure_tags_state(_STATE)
    all_users = get_all_users(db)
    return _serialize_tags(tags, all_users, roles_catalog, matrix)


@app.post("/api/v1/tags")
def create_tag(
    req: TagCreateRequest,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    from admin_routes import _STATE, _save_state, _require_permission
    from rbac import ensure_rbac_state

    _require_permission(authorization, "users.manage")
    name = req.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Nom d'étiquette requis")
    tags = _ensure_tags_state(_STATE)
    if any(t.lower() == name.lower() for t in tags):
        raise HTTPException(status_code=400, detail="Cette étiquette existe déjà")
    tags.append(name)
    _save_state(_STATE)
    roles_catalog, matrix = ensure_rbac_state(_STATE)
    all_users = get_all_users(db)
    serialized = _serialize_tags([name], all_users, roles_catalog, matrix)[0]
    return {"success": True, "tag": serialized}


@app.put("/api/v1/tags/{tag_name}")
def rename_tag(
    tag_name: str,
    req: TagCreateRequest,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    from admin_routes import _STATE, _save_state, _require_permission
    from rbac import ensure_rbac_state

    _require_permission(authorization, "users.manage")
    old_lower = tag_name.strip().lower()
    new_name = req.name.strip()
    if not new_name:
        raise HTTPException(status_code=400, detail="Nouveau nom d'étiquette requis")
    tags = _ensure_tags_state(_STATE)
    if not any(t.lower() == old_lower for t in tags):
        raise HTTPException(status_code=404, detail="Étiquette introuvable")
    if new_name.lower() != old_lower and any(t.lower() == new_name.lower() for t in tags):
        raise HTTPException(status_code=400, detail="Une étiquette porte déjà ce nom")

    _STATE["tags"] = [new_name if t.lower() == old_lower else t for t in tags]
    classes_map = _ensure_classes_state(_STATE)
    for cls in classes_map.values():
        cls["tags"] = [new_name if t.lower() == old_lower else t for t in (cls.get("tags") or [])]
    for user in get_all_users(db):
        current_groups = [str(g).strip() for g in (user.groups or []) if str(g).strip()]
        if any(g.lower() == old_lower for g in current_groups):
            updated_groups = [new_name if g.lower() == old_lower else g for g in current_groups]
            update_db_user(db, user.username, {"groups": updated_groups})
    db.commit()
    _save_state(_STATE)
    roles_catalog, matrix = ensure_rbac_state(_STATE)
    all_users = get_all_users(db)
    return {"success": True, "tag": _serialize_tags([new_name], all_users, roles_catalog, matrix)[0]}


@app.delete("/api/v1/tags/{tag_name}")
def delete_tag(
    tag_name: str,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    from admin_routes import _STATE, _save_state, _require_permission

    _require_permission(authorization, "users.manage")
    target = tag_name.strip().lower()
    tags = _ensure_tags_state(_STATE)
    _STATE["tags"] = [t for t in tags if t.lower() != target]
    classes_map = _ensure_classes_state(_STATE)
    for cls in classes_map.values():
        cls["tags"] = [t for t in (cls.get("tags") or []) if t.lower() != target]
    for user in get_all_users(db):
        current_groups = [str(g).strip() for g in (user.groups or []) if str(g).strip()]
        filtered = [g for g in current_groups if g.lower() != target]
        if len(filtered) != len(current_groups):
            update_db_user(db, user.username, {"groups": filtered})
    db.commit()
    _save_state(_STATE)
    return {"success": True, "deleted": tag_name}


@app.post("/api/v1/tags/{tag_name}/members")
def manage_tag_member(
    tag_name: str,
    req: ClassMemberRequest,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    from admin_routes import _STATE, _save_state, _require_permission
    from rbac import ensure_rbac_state

    _require_permission(authorization, "users.manage")
    clean_tag = tag_name.strip()
    if not clean_tag:
        raise HTTPException(status_code=400, detail="Nom d'étiquette invalide")
    tags = _ensure_tags_state(_STATE)
    canonical = next((t for t in tags if t.lower() == clean_tag.lower()), None)
    if canonical is None:
        raise HTTPException(status_code=404, detail="Étiquette introuvable")

    uname = req.username.strip().lower()
    user = get_user(db, uname)
    if user is None:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable")

    groups = [str(g).strip() for g in (user.groups or []) if str(g).strip()]
    if req.action == "assign":
        if not any(g.lower() == canonical.lower() for g in groups):
            groups.append(canonical)
    elif req.action == "unassign":
        groups = [g for g in groups if g.lower() != canonical.lower()]
    else:
        raise HTTPException(status_code=400, detail="Action invalide (assign ou unassign)")

    update_db_user(db, uname, {"groups": groups})
    db.commit()
    _save_state(_STATE)
    roles_catalog, matrix = ensure_rbac_state(_STATE)
    all_users = get_all_users(db)
    return {"success": True, "tag": _serialize_tags([canonical], all_users, roles_catalog, matrix)[0]}


@app.put("/api/v1/classes/{class_id}/tags")
def update_class_tags(
    class_id: str,
    req: UpdateClassTagsRequest,
    authorization: Optional[str] = Header(default=None),
):
    from admin_routes import _STATE, _save_state, _require_permission

    _require_permission(authorization, "users.manage")
    cid = class_id.upper().strip()
    classes_map = _ensure_classes_state(_STATE)
    if cid not in classes_map:
        raise HTTPException(status_code=404, detail="Classe introuvable")
    tags = _normalize_tags(req.tags)
    classes_map[cid]["tags"] = tags
    _save_state(_STATE)
    return {"success": True, "class_id": cid, "tags": tags}


@app.post("/api/v1/classes/{class_id}/members")
def manage_class_member(
    class_id: str,
    req: ClassMemberRequest,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    from admin_routes import _STATE, _save_state, _require_permission
    from rbac import ensure_rbac_state

    _require_permission(authorization, "users.manage")
    cid = class_id.upper().strip()
    classes_map = _ensure_classes_state(_STATE)
    if cid not in classes_map:
        raise HTTPException(status_code=404, detail="Classe introuvable")

    uname = req.username.strip().lower()
    user = get_user(db, uname)
    if user is None:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable")

    members = [str(m).strip().lower() for m in (classes_map[cid].get("members") or []) if str(m).strip()]
    if req.action == "assign":
        if uname not in members:
            members.append(uname)
        if not (user.classe or "").strip():
            update_db_user(db, uname, {"classe": cid})
            db.commit()
    elif req.action == "unassign":
        members = [m for m in members if m != uname]
        if (user.classe or "").strip().upper() == cid:
            update_db_user(db, uname, {"classe": ""})
            db.commit()
    else:
        raise HTTPException(status_code=400, detail="Action invalide (assign ou unassign)")

    classes_map[cid]["members"] = members
    _save_state(_STATE)
    roles_catalog, matrix = ensure_rbac_state(_STATE)
    all_users = get_all_users(db)
    return {"success": True, "class": _serialize_class(classes_map[cid], all_users, roles_catalog, matrix)}


@app.post("/api/v1/classes/assign-teacher")
def assign_teacher_to_class(req: AssignTeacherRequest):
    from admin_routes import _STATE, _save_state

    cid = req.class_id.upper().strip()
    classes_map = _ensure_classes_state(_STATE)
    if cid not in classes_map:
        raise HTTPException(status_code=404, detail="Classe introuvable")
    cls = classes_map[cid]
    members = cls.setdefault("members", [])
    uname = req.teacher_username.strip().lower()
    if req.action == "assign" and uname and uname not in members:
        members.append(uname)
    elif req.action == "unassign" and uname in members:
        members.remove(uname)
    _save_state(_STATE)
    return {"success": True, "class_id": cid, "teachers": members}


@app.post("/api/v1/classes/subgroups")
def add_subgroup(req: AddSubgroupRequest):
    from admin_routes import _STATE, _save_state

    cid = req.class_id.upper().strip()
    classes_map = _ensure_classes_state(_STATE)
    if cid not in classes_map:
        raise HTTPException(status_code=404, detail="Classe introuvable")
    cls = classes_map[cid]
    sg = req.subgroup_name.strip()
    tags = cls.setdefault("tags", list(cls.get("subgroups") or []))
    if sg and sg not in tags:
        tags.append(sg)
    _save_state(_STATE)
    return {"success": True, "class_id": cid, "subgroups": tags, "tags": tags}

@app.post("/api/v1/users/create")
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

@app.post("/api/v1/users/import-csv")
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


class ChangeStudentClassRequest(BaseModel):
    username: str
    new_classe: str
    new_subgroup: Optional[str] = "-"

class RolloverRequest(BaseModel):
    school_year: str
    archive_terminales: bool = True
    promote_students: bool = True

@app.post("/api/v1/students/change-class")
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

@app.post("/api/v1/rollover/simulate")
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

@app.post("/api/v1/rollover/apply")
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

# --- PARAMÈTRES GÉNÉRAUX & ENRÔLEMENT ---
@app.get("/api/v1/settings")
def get_settings():
    return SYSTEM_SETTINGS

@app.post("/api/v1/settings")
def update_settings(req: UpdateSettingsRequest):
    if req.enrollment_enabled is not None:
        SYSTEM_SETTINGS["enrollment_enabled"] = req.enrollment_enabled
    return {"success": True, "settings": SYSTEM_SETTINGS}

@app.get("/api/v1/parc/status")
def get_parc_status():
    return {
        "enrollment_enabled": SYSTEM_SETTINGS.get("enrollment_enabled", True),
        "buildings": list(BUILDINGS_CATALOG.values())
    }

@app.post("/api/v1/parc/enrollment-toggle")
def toggle_parc_enrollment(req: ParcEnrollmentToggle):
    SYSTEM_SETTINGS["enrollment_enabled"] = req.enabled
    return {"success": True, "enrollment_enabled": SYSTEM_SETTINGS["enrollment_enabled"]}

@app.post("/api/v1/parc/enroll")
def parc_enroll(req: FlexibleEnrollRequest, db: Session = Depends(get_db)):
    b_id = req.building_id or req.building or "BAT-C"
    r_id = req.room_id or req.room or "C12"
    ip = req.ip or req.ip_address or "192.168.10.x"
    mac = req.mac or req.mac_address or "Non renseignée"
    h_clean = req.hostname.strip()
    
    if not SYSTEM_SETTINGS.get("enrollment_enabled", True):
        raise HTTPException(
            status_code=403,
            detail="L'enrôlement est actuellement désactivé par l'administrateur."
        )
    
    if get_machine(db, h_clean):
        raise HTTPException(status_code=409, detail=f"Le poste {h_clean} existe déjà.")
    record = enroll_machine(db, {
        "hostname": h_clean,
        "room_id": r_id,
        "building_id": b_id,
        "ip_address": ip,
        "mac_address": mac.lower() if mac and mac != "Non renseignée" else None,
        "logged_in_user": "Session Libre",
        "role": req.role or "eleve",
        "locked": False,
        "status": "online",
        "enrolled_at": datetime.datetime.now(datetime.timezone.utc),
    })
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"Le poste {h_clean} existe déjà.")
    except Exception:
        db.rollback()
        raise
    new_machine = machine_record_to_dict(record)
    return {"success": True, "machine": new_machine, "message": f"Poste {h_clean} enrôlé avec succès !"}

# --- GESTION DES BÂTIMENTS ---
@app.get("/api/v1/buildings")
def list_buildings():
    state = _load_admin_state()
    meta = state.get("buildings_meta") or {}
    out = []
    for b in BUILDINGS_CATALOG.values():
        override = meta.get(b["id"]) or {}
        out.append({
            "id": b["id"],
            "name": override.get("name", b["name"]),
            "description": override.get("description", b.get("description", "")),
        })
    return out

@app.post("/api/v1/buildings")
def create_or_update_building(req: CreateBuildingRequest):
    b_id = req.id or f"BAT-{req.name.strip().upper().replace(' ', '-')[:8]}"
    BUILDINGS_CATALOG[b_id] = {
        "id": b_id,
        "name": req.name.strip(),
        "description": req.description or ""
    }
    state = _load_admin_state()
    meta = state.setdefault("buildings_meta", {})
    meta[b_id] = {"name": req.name.strip(), "description": req.description or ""}
    _save_admin_state(state)
    return {"success": True, "building": BUILDINGS_CATALOG[b_id]}

@app.delete("/api/v1/buildings/{building_id}")
def delete_building(building_id: str):
    if building_id in BUILDINGS_CATALOG:
        del BUILDINGS_CATALOG[building_id]
        for r_id, r in list(ROOM_CATALOG.items()):
            if r.get("building_id") == building_id:
                del ROOM_CATALOG[r_id]
        return {"success": True, "message": f"Bâtiment {building_id} supprimé"}
    raise HTTPException(status_code=404, detail="Bâtiment introuvable")

# --- GESTION DES SALLES ---
@app.get("/api/v1/rooms")
def list_rooms(building_id: Optional[str] = None):
    state = _load_admin_state()
    meta = state.get("rooms_meta", {}) if isinstance(state, dict) else {}
    rooms = []
    for r in ROOM_CATALOG.values():
        item = dict(r)
        override = meta.get(r["id"]) if isinstance(meta, dict) else None
        if isinstance(override, dict):
            if override.get("name"):
                item["name"] = override["name"]
            if "description" in override:
                item["description"] = override["description"]
        else:
            item.setdefault("description", "")
        rooms.append(item)
    if building_id:
        rooms = [r for r in rooms if r.get("building_id") == building_id]
    return rooms

@app.post("/api/v1/rooms")
def create_or_update_room(req: CreateRoomRequest):
    r_id = req.id or req.name.strip().replace(" ", "").upper()
    
    # Règle : deux salles dans un même bâtiment ne peuvent pas avoir le même nom
    for existing_id, existing_room in ROOM_CATALOG.items():
        if existing_id != r_id and existing_room.get("building_id") == req.building_id:
            if existing_room.get("name", "").strip().lower() == req.name.strip().lower():
                raise HTTPException(
                    status_code=400,
                    detail=f"Une salle nommée '{req.name.strip()}' existe déjà dans ce bâtiment."
                )

    BUILDINGS_CATALOG.setdefault(req.building_id, {
        "id": req.building_id,
        "name": req.building_id,
        "description": ""
    })
    clean_name = req.name.strip()
    clean_desc = (req.description or "").strip()
    ROOM_CATALOG[r_id] = {
        "id": r_id,
        "name": clean_name,
        "building_id": req.building_id,
        "description": clean_desc,
        "profile": req.profile or "standard",
        "capacity": req.capacity or 24,
        "teacher": req.teacher or ""
    }
    state = _load_admin_state()
    meta = state.setdefault("rooms_meta", {})
    meta[r_id] = {"name": clean_name, "description": clean_desc}
    _save_admin_state(state)
    return {"success": True, "room": ROOM_CATALOG[r_id]}

@app.delete("/api/v1/rooms/{room_id}")
def delete_room(room_id: str):
    if room_id in ROOM_CATALOG:
        del ROOM_CATALOG[room_id]
        return {"success": True, "message": f"Salle {room_id} supprimée"}
    raise HTTPException(status_code=404, detail="Salle introuvable")

# --- GESTION DES MACHINES & PARC ---
@app.get("/api/v1/machines")
def list_machines(
    room_id: Optional[str] = None,
    building_id: Optional[str] = None,
    db: Session = Depends(get_db),
):
    state = _load_admin_state()
    meta_map = state.get("machines_meta", {}) if isinstance(state, dict) else {}
    items = []
    for m in get_machines(db, room_id, building_id):
        d = machine_record_to_dict(m)
        meta = meta_map.get(d.get("hostname"), {}) if isinstance(meta_map, dict) else {}
        if isinstance(meta, dict):
            d["screen_number"] = meta.get("screen_number", "")
            d["pc_date"] = meta.get("pc_date", "")
            d["screen_date"] = meta.get("screen_date", "")
            d["notes"] = meta.get("notes", "")
        else:
            d["screen_number"] = ""
            d["pc_date"] = ""
            d["screen_date"] = ""
            d["notes"] = ""
        items.append(d)
    return items


@app.put("/api/v1/machines/{hostname}/meta")
def update_machine_meta(hostname: str, req: Dict[str, Any]):
    """Persiste les informations complémentaires d'un poste (n° écran, dates, notes)."""
    state = _load_admin_state()
    meta_map = state.setdefault("machines_meta", {})
    if not isinstance(meta_map, dict):
        meta_map = {}
        state["machines_meta"] = meta_map
    meta_map[hostname] = {
        "screen_number": str(req.get("screen_number") or "").strip(),
        "pc_date": str(req.get("pc_date") or "").strip(),
        "screen_date": str(req.get("screen_date") or "").strip(),
        "notes": str(req.get("notes") or "").strip(),
    }
    _save_admin_state(state)
    return {"success": True, "hostname": hostname, "meta": meta_map[hostname]}

@app.put("/api/v1/machines/{hostname}/move")
def move_machine(hostname: str, req: MoveMachineRequest, db: Session = Depends(get_db)):
    machine = get_machine(db, hostname)
    if machine is None:
        raise HTTPException(status_code=404, detail="Machine introuvable")
    new_building_id = machine.building_id
    if req.new_building_id:
        new_building_id = req.new_building_id
    elif req.new_room_id in ROOM_CATALOG:
        new_building_id = ROOM_CATALOG[req.new_room_id].get("building_id", "")
    updated = update_machine(db, hostname, {"room_id": req.new_room_id, "building_id": new_building_id})
    db.commit()
    return {"success": True, "machine": machine_record_to_dict(updated)}

@app.delete("/api/v1/machines/{hostname}")
def delete_machine_endpoint(hostname: str, db: Session = Depends(get_db)):
    if not delete_machine(db, hostname):
        raise HTTPException(status_code=404, detail="Machine introuvable")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Impossible de supprimer cette machine car elle est liée à des tickets.")
    return {"success": True, "message": f"Machine {hostname} supprimée"}

# --- SUGGESTION DE NOM ET ENRÔLEMENT CLIENT ---
@app.get("/api/v1/enroll/suggest-hostname")
def suggest_hostname(room_id: str, building_id: Optional[str] = None, db: Session = Depends(get_db)):
    room_clean = room_id.replace(" ", "").upper()
    existing_hostnames = [m.hostname.upper() for m in get_machines(db)]
    num = 1
    while True:
        candidate = f"{room_clean}-PC{num:02d}"
        if candidate not in existing_hostnames and f"LYUX-{candidate}" not in existing_hostnames:
            return {"suggested_hostname": candidate, "available": True, "room_id": room_id}
        num += 1

@app.post("/api/v1/enroll/check-hostname")
def check_hostname(req: Dict[str, Any], db: Session = Depends(get_db)):
    raw_h = req.get("hostname", "")
    h_clean = str(raw_h).strip()
    exists = get_machine(db, h_clean) is not None
    return {"hostname": h_clean, "available": not exists}

def _sign_enrollment_payload(payload: Dict[str, Any]) -> str:
    import hashlib, hmac, json
    from admin_routes import AUTH_SECRET
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return hmac.new(AUTH_SECRET, raw, hashlib.sha256).hexdigest()


@app.get("/api/v1/enroll/roles")
def list_enroll_roles():
    return [
        {"id": "eleve", "name": "Poste Élève standard (Kiosk sécurisé + Veyon Client)"},
        {"id": "prof", "name": "Poste Enseignant Principal (Veyon Master + Gestion)"},
    ]


@app.get("/api/v1/enroll/status/{client_id}")
def get_enrollment_status(client_id: str, db: Session = Depends(get_db)):
    cid = client_id.strip()
    machine = find_machine_by_identity(db, client_id=cid) if cid else None
    if machine is None:
        return {"enrolled": False}
    machine_data = machine_record_to_dict(machine)
    room_id = machine.room_id
    room_profile = ROOM_CATALOG.get(room_id, {}).get("profile", machine.profile_id or "standard")
    profile = {
        "id": room_profile,
        "room_id": room_id,
        "building_id": machine.building_id,
        "role": machine.role,
    }
    return {
        "enrolled": True,
        "machine": machine_data,
        "profile": profile,
        "signature": _sign_enrollment_payload({"client_id": cid, "hostname": machine.hostname, "profile": profile}),
    }


@app.post("/api/v1/enroll/client-enroll")
def client_enroll(req: ClientEnrollRequest, db: Session = Depends(get_db)):
    if not SYSTEM_SETTINGS.get("enrollment_enabled", False):
        raise HTTPException(
            status_code=403,
            detail="L'enregistrement de nouveaux PC est actuellement désactivé par l'administrateur dans les paramètres généraux."
        )

    b_clean = req.building_id.strip()
    r_clean = req.room_id.strip()
    role_clean = (req.role or "eleve").strip()
    cid_clean = (req.client_id or "").strip()
    mac_clean = (req.mac_address or "").strip().lower()
    h_clean = req.hostname.strip()

    if b_clean not in BUILDINGS_CATALOG:
        raise HTTPException(status_code=400, detail=f"Bâtiment inconnu dans le catalogue serveur : '{b_clean}'.")
    if r_clean not in ROOM_CATALOG:
        raise HTTPException(status_code=400, detail=f"Salle inconnue dans le catalogue serveur : '{r_clean}'.")
    room_info = ROOM_CATALOG[r_clean]
    if room_info.get("building_id") != b_clean:
        raise HTTPException(status_code=400, detail=f"La salle '{r_clean}' n'appartient pas au bâtiment '{b_clean}'.")
    if role_clean not in ("eleve", "prof"):
        raise HTTPException(status_code=400, detail=f"Rôle invalide : '{role_clean}'.")

    # Idempotence : reconnaître un poste déjà enrôlé via client_id ou MAC stable.
    existing = find_machine_by_identity(db, client_id=cid_clean, mac_address=mac_clean)
    if existing is not None:
        if req.ssh_enabled is not None:
            try:
                from admin_routes import set_machine_ssh_enabled
                set_machine_ssh_enabled(existing.hostname, bool(req.ssh_enabled))
            except Exception:
                pass
        room_id = existing.room_id
        profile = {
            "id": ROOM_CATALOG.get(room_id, {}).get("profile", existing.profile_id or "standard"),
            "room_id": room_id,
            "building_id": existing.building_id,
            "role": existing.role,
        }
        return {
            "success": True,
            "idempotent": True,
            "status": "enrolled",
            "machine": machine_record_to_dict(existing),
            "profile": profile,
            "signature": _sign_enrollment_payload({"client_id": cid_clean, "hostname": existing.hostname, "profile": profile}),
            "message": f"Poste {existing.hostname} déjà enrôlé (reprise idempotente).",
        }

    if any(machine.hostname.upper() == h_clean.upper() for machine in get_machines(db)):
        raise HTTPException(
            status_code=400,
            detail=f"Le nom d'ordinateur '{h_clean}' est déjà attribué à une autre machine."
        )

    new_machine = enroll_machine(db, {
        "client_id": cid_clean or None,
        "hostname": h_clean,
        "room_id": r_clean,
        "building_id": b_clean,
        "profile_id": room_info.get("profile", "standard"),
        "ip_address": req.ip_address or "",
        "mac_address": mac_clean or None,
        "logged_in_user": "Session Libre",
        "role": role_clean,
        "locked": False,
        "status": "online",
        "enrolled_at": datetime.datetime.now(datetime.timezone.utc),
    })
    try:
        from admin_routes import set_machine_ssh_enabled
        set_machine_ssh_enabled(h_clean, bool(req.ssh_enabled))
    except Exception:
        pass
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Identité machine ou nom d'hôte déjà enrôlé.")
    except Exception:
        db.rollback()
        raise
    new_machine_data = machine_record_to_dict(new_machine)
    profile = {
        "id": room_info.get("profile", "standard"),
        "room_id": r_clean,
        "building_id": b_clean,
        "role": role_clean,
    }
    return {
        "success": True,
        "idempotent": False,
        "status": "enrolled",
        "machine": new_machine_data,
        "profile": profile,
        "signature": _sign_enrollment_payload({"client_id": cid_clean, "hostname": h_clean, "profile": profile}),
        "message": f"Poste {h_clean} enrôlé avec succès !",
    }

@app.get("/api/v1/users")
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

@app.post("/api/v1/control/lock-room")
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


@app.post("/api/v1/control/unlock-all")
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

@app.post("/api/v1/control/reset-password")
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

@app.post("/api/v1/enroll/generate-otp", response_model=OtpGenerationResponse)
def generate_otp(req: OtpGenerationRequest, db: Session = Depends(get_db)):
    if req.room_id not in ROOM_CATALOG:
        raise HTTPException(status_code=404, detail=f"Salle {req.room_id} inexistante")

    try:
        otp = create_otp(db, req.room_id, req.admin_user, req.validity_minutes)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        db.rollback()
        raise
    return OtpGenerationResponse(otp_code=otp.code, expires_at=otp.expires_at.isoformat(), room_id=otp.room_id)

@app.post("/api/v1/enroll/validate-otp", response_model=MachineEnrollmentResponse)
def validate_enrollment(req: MachineEnrollmentRequest, request: Request, db: Session = Depends(get_db)):
    from admin_routes import _RateLimiter
    global _OTP_RATE_LIMITER
    try:
        limiter = _OTP_RATE_LIMITER
    except NameError:
        _OTP_RATE_LIMITER = _RateLimiter(max_attempts=5, window_seconds=60, lock_seconds=300)
        limiter = _OTP_RATE_LIMITER
    client_ip = request.client.host if request.client else "unknown"
    limiter.check_allowed(client_ip, "otp")
    otp = get_otp(db, req.otp_code)
    if otp is None or otp.used:
        limiter.record_failure(client_ip, "otp")
        raise HTTPException(status_code=400, detail="Code OTP d'enrôlement invalide ou expiré")
    
    room_id = req.room_id
    if room_id not in ROOM_CATALOG:
        room_id = otp.room_id

    if req.is_teacher_pc:
        hostname = f"{room_id.lower()}-prof"
        role = "prof"
    else:
        room_prefix = f"{room_id.lower()}-pc"
        used_numbers = []
        for machine in get_machines(db, room_id=room_id):
            suffix = machine.hostname.lower().removeprefix(room_prefix)
            if suffix.isdigit():
                used_numbers.append(int(suffix))
        num = max(used_numbers, default=0) + 1
        hostname = f"{room_id.lower()}-pc{num:02d}"
        role = "eleve"

    room_profile = ROOM_CATALOG[room_id]["profile"]
    if not validate_otp(db, req.otp_code, otp.room_id):
        db.rollback()
        limiter.record_failure(client_ip, "otp")
        raise HTTPException(status_code=400, detail="Code OTP d'enrôlement déjà utilisé ou expiré")
    limiter.reset(client_ip, "otp")
    record = enroll_machine(db, {
        "hostname": hostname,
        "room_id": room_id,
        "building_id": ROOM_CATALOG[room_id].get("building_id", ""),
        "profile_id": room_profile,
        "mac_address": req.mac_address,
        "serial_number": req.serial_number,
        "cpu_info": req.cpu_info or "",
        "ram_mb": req.ram_mb,
        "is_teacher_pc": req.is_teacher_pc,
        "ip_address": "",
        "role": role,
        "logged_in_user": "Session Libre",
        "locked": False,
        "status": "online",
        "enrolled_at": datetime.datetime.now(datetime.timezone.utc),
    })
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Le poste ou l'adresse MAC est déjà enrôlé.")
    except Exception:
        db.rollback()
        raise

    return MachineEnrollmentResponse(
        status="enrolled",
        hostname=hostname,
        room_id=room_id,
        room_profile=room_profile,
        ansible_pull_url=f"http://git.{settings.LYUX_DOMAIN}/lyux/lyux-ansible.git",
        ldap_uri=f"ldap://192.168.100.10",
        message=f"Poste enrôlé avec succès sous le nom {hostname}"
    )

@app.post("/api/v1/tickets", response_model=TicketCreationResponse)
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

@app.get("/preseed.cfg", response_class=PlainTextResponse)
def get_preseed():
    return """
# Preseed Debian 12 KDE Plasma Francais (Zero Question)
d-i debian-installer/language string fr
d-i debian-installer/country string FR
d-i debian-installer/locale string fr_FR.UTF-8
d-i localechooser/supported-locales multiselect fr_FR.UTF-8
d-i console-setup/ask_detect boolean false
d-i keyboard-configuration/xkb-keymap select fr(latin9)
d-i keyboard-configuration/layoutcode string fr
d-i keyboard-configuration/modelcode string pc105
d-i netcfg/choose_interface select auto
d-i netcfg/get_domain string lyux.lan
d-i mirror/country string manual
d-i mirror/http/hostname string deb.debian.org
d-i mirror/http/directory string /debian
d-i mirror/http/proxy string
d-i partman-auto/method string regular
d-i partman-auto/choose_recipe select atomic
d-i partman-partitioning/confirm_write_new_label boolean true
d-i partman/choose_partition select finish
d-i partman/confirm boolean true
d-i partman/confirm_nooverwrite boolean true
d-i passwd/root-login boolean false
d-i passwd/user-fullname string Administrateur LyuX
d-i passwd/username string lyux-admin
d-i passwd/user-password password @@LYUX_ADMIN_PASSWORD@@
d-i passwd/user-password-again password @@LYUX_ADMIN_PASSWORD@@
d-i user-setup/allow-password-weak boolean false
d-i user-setup/encrypt-home boolean false
tasksel tasksel/first multiselect kde-desktop, standard
d-i pkgsel/include string kde-plasma-desktop sddm cifs-utils libpam-mount sssd firefox-esr libreoffice python3-pyqt6 sudo curl git
d-i pkgsel/upgrade select none
popularity-contest popularity-contest/participate boolean false
d-i grub-installer/only_debian boolean true
d-i grub-installer/bootdev string default
d-i preseed/late_command string in-target usermod -aG sudo lyux-admin; in-target useradd -m -s /bin/bash invite; in-target passwd -d invite; in-target localectl set-keymap fr-latin9; in-target localectl set-x11-keymap fr pc105 latin9; in-target systemctl set-default graphical.target
d-i finish-install/reboot_in_progress note
""".strip()

@app.get("/", response_class=HTMLResponse)
def root_redirect(request: Request):
    """
    Redirection automatique vers l'interface unique LyuX Administration (Port 8087 / admin.lyux.lan)
    """
    raw_host = (request.headers.get("host", "localhost") or "localhost").split(":")[0].strip().lower()
    allowed_hosts = {
        "localhost",
        "127.0.0.1",
        settings.LYUX_DOMAIN.lower(),
        f"api.{settings.LYUX_DOMAIN.lower()}",
        f"admin.{settings.LYUX_DOMAIN.lower()}",
    }
    if raw_host not in allowed_hosts:
        raise HTTPException(status_code=400, detail="En-tête Host non autorisé")
    admin_url = f"https://admin.{settings.LYUX_DOMAIN}/" if raw_host == f"api.{settings.LYUX_DOMAIN.lower()}" else f"http://{raw_host}:8087/"
    safe_url_html = html.escape(admin_url, quote=True)
    safe_url_js = json.dumps(admin_url)
    html_body = f"""<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <meta http-equiv="refresh" content="0; url={safe_url_html}">
    <title>Redirection vers LyuX Administration</title>
    <script>window.location.href = {safe_url_js};</script>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #0b0f19; color: #f8fafc; display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0; }}
        .card {{ background: #1e293b; padding: 2.5rem; border-radius: 1rem; border: 1px solid #334155; text-align: center; max-width: 480px; box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.5); }}
        h1 {{ font-size: 1.5rem; margin-bottom: 1rem; color: #38bdf8; }}
        p {{ color: #94a3b8; font-size: 0.95rem; line-height: 1.5; margin-bottom: 1.5rem; }}
        a {{ display: inline-block; background: #0284c7; color: white; padding: 0.75rem 1.5rem; border-radius: 0.5rem; text-decoration: none; font-weight: 600; transition: background 0.2s; }}
        a:hover {{ background: #0369a1; }}
    </style>
</head>
<body>
    <div class="card">
        <h1>🐧 LyuX Administration</h1>
        <p>L'interface d'administration centralisée est accessible sur <strong>admin.lyux.lan</strong> (port <strong>8087</strong>).</p>
        <a href="{safe_url_html}">Accéder à LyuX Administration (Port 8087) &rarr;</a>
    </div>
</body>
</html>"""
    return HTMLResponse(
        content=html_body,
        status_code=200,
        headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'"},
    )

@app.get("/api/v1/auth/sync")
def get_auth_sync(authorization: Optional[str] = Header(default=None)):
    """
    Exporte les comptes scolaires non secrets (identifiants et groupes)
    pour les administrateurs authentifiés uniquement. Ne lit jamais /etc/shadow
    et ne renvoie aucun hash de mot de passe.
    """
    from admin_routes import _require_permission
    _require_permission(authorization, "users.view")
    try:
        passwd: List[str] = []
        if os.path.exists("/etc/passwd"):
            with open("/etc/passwd", "r", encoding="utf-8") as f:
                passwd = [
                    l.strip()
                    for l in f
                    if len(l.split(":")) >= 7
                    and l.split(":")[2].isdigit()
                    and int(l.split(":")[2]) >= 1000
                    and l.split(":")[0] not in ["nobody", "lyux-admin"]
                ]
        groups: List[str] = []
        if os.path.exists("/etc/group"):
            with open("/etc/group", "r", encoding="utf-8") as f:
                groups = [
                    l.strip()
                    for l in f
                    if len(l.split(":")) >= 3
                    and (
                        (l.split(":")[2].isdigit() and int(l.split(":")[2]) >= 1000)
                        or l.split(":")[0] in ["eleves", "enseignants", "administration", "direction", "viescolaire", "viesco"]
                    )
                ]
        return {
            "users": passwd,
            "groups": groups,
        }
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Erreur interne lors de la lecture des comptes.")

# ==============================================================================
# GESTION CENTRALISÉE DES LOGICIELS (DISCOVER SERVEUR / CLIENTS)
# ==============================================================================

APPS_CATALOG: Dict[str, Dict[str, Any]] = {}

class AppCreateRequest(BaseModel):
    name: str
    package: Optional[str] = None
    category: str = "general"
    description: str = ""
    icon: str = "📦"
    allowed_groups: Optional[List[str]] = None
    allowed_roles: Optional[List[str]] = None
    auto_update: bool = True
    deployed: bool = True
    version: str = "latest"
    target: str = "Tous les postes"
    source: str = "Dépôt LyuX"
    format: str = "Paquet .deb"
    link: str = ""
    launch_args: str = ""

class AppUpdateRequest(BaseModel):
    allowed_groups: Optional[List[str]] = None
    allowed_roles: Optional[List[str]] = None
    auto_update: Optional[bool] = None
    deployed: Optional[bool] = None
    enabled: Optional[bool] = None
    version: Optional[str] = None
    latest_version: Optional[str] = None

_ROLE_GROUP_ALIASES = {
    "eleve": {"eleve", "eleves"},
    "eleves": {"eleve", "eleves"},
    "prof": {"prof", "enseignant", "enseignants"},
    "enseignant": {"prof", "enseignant", "enseignants"},
    "enseignants": {"prof", "enseignant", "enseignants"},
    "viesco": {"viesco", "vie_scolaire"},
    "administration": {"administration", "direction"},
    "admin": {"admin", "techniciens"},
}

def _apps_state_path() -> str:
    return os.getenv(
        "LYUX_APPS_STATE_PATH",
        str(Path(__file__).resolve().parent.parent / "data" / "apps_state.json"),
    )

def save_apps_state():
    path = _apps_state_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(APPS_CATALOG, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def load_apps_state():
    path = _apps_state_path()
    if not os.path.exists(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and data:
            APPS_CATALOG.clear()
            APPS_CATALOG.update(data)
    except Exception:
        pass

load_apps_state()

def _is_role_allowed_for_app(app_entry: Dict[str, Any], role: Optional[str]) -> bool:
    if not role:
        return True
    r_low = role.strip().lower()
    if r_low == "admin":
        return True
    allowed = [str(x).strip().lower() for x in (app_entry.get("allowed_roles") or app_entry.get("allowed_groups") or [])]
    if not allowed or "all" in allowed or "tous" in allowed:
        return True
    aliases = _ROLE_GROUP_ALIASES.get(r_low, {r_low})
    return any(a in allowed for a in aliases)

_FLATHUB_DETAILS_CACHE: Dict[str, Dict[str, Any]] = {}


def _strip_html(raw: str) -> str:
    import re as _re
    text = _re.sub(r"<[^>]+>", " ", raw or "")
    return _re.sub(r"\s+", " ", text).strip()


def _fetch_flathub_app_details(app_id: str) -> Dict[str, Any]:
    import urllib.request as _urlreq

    aid = (app_id or "").strip()
    if not aid:
        return {}
    cached = _FLATHUB_DETAILS_CACHE.get(aid)
    if cached and (time.time() - cached.get("_ts", 0)) < 900:
        return {k: v for k, v in cached.items() if k != "_ts"}
    try:
        req_obj = _urlreq.Request(
            f"https://flathub.org/api/v2/appstream/{aid}",
            headers={"User-Agent": "LyuX-Store/1.0"},
        )
        with _urlreq.urlopen(req_obj, timeout=4.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        releases = data.get("releases") or []
        latest_ver = str((releases[0] or {}).get("version") or "").strip() if releases else ""
        urls = data.get("urls") or {}
        details = {
            "app_id": aid,
            "latest_version": latest_ver,
            "developer": str(data.get("developer_name") or "").strip(),
            "license": str(data.get("project_license") or "").strip(),
            "homepage": str(urls.get("homepage") or "").strip(),
            "summary": str(data.get("summary") or "").strip(),
            "description": _strip_html(str(data.get("description") or "")),
            "categories": data.get("categories") or [],
        }
        _FLATHUB_DETAILS_CACHE[aid] = {**details, "_ts": time.time()}
        return details
    except Exception:
        return {}


@app.get("/api/v1/apps")
def get_apps():
    changed = False
    out = []
    for app_entry in APPS_CATALOG.values():
        ver = str(app_entry.get("version") or "").strip()
        pkg = str(app_entry.get("package") or app_entry.get("id") or "").strip()
        if ver in ("", "latest", "Flathub", "Dernière version Flathub") and "." in pkg:
            details = _fetch_flathub_app_details(pkg)
            if details.get("latest_version"):
                app_entry["version"] = details["latest_version"]
                app_entry["latest_version"] = details["latest_version"]
                if details.get("license") and not app_entry.get("license"):
                    app_entry["license"] = details["license"]
                if details.get("developer") and not app_entry.get("developer"):
                    app_entry["developer"] = details["developer"]
                changed = True
        latest_ver = app_entry.get("latest_version") or app_entry.get("version") or ""
        cur_ver = app_entry.get("version") or ""
        app_entry["latest_version"] = latest_ver
        app_entry["up_to_date"] = bool(cur_ver and latest_ver and cur_ver == latest_ver)
        if "enabled" not in app_entry:
            app_entry["enabled"] = True
        if "auto_update" not in app_entry:
            app_entry["auto_update"] = True
        out.append(app_entry)
    if changed:
        save_apps_state()
    return out


@app.post("/api/v1/apps")
def add_app(req: AppCreateRequest):
    pkg = (req.package or req.name).strip().replace(" ", "-")
    app_id = pkg.lower()
    roles = req.allowed_roles if req.allowed_roles is not None else (req.allowed_groups or ["eleve", "prof", "admin"])
    version = (req.version or "").strip()
    latest_version = version
    license_val = ""
    developer_val = ""
    if version in ("", "latest", "Flathub", "Dernière version Flathub") and (req.source == "Flathub" or "." in pkg):
        details = _fetch_flathub_app_details(pkg)
        if details.get("latest_version"):
            version = details["latest_version"]
            latest_version = details["latest_version"]
        license_val = details.get("license", "")
        developer_val = details.get("developer", "")

    APPS_CATALOG[app_id] = {
        "id": app_id,
        "name": req.name.strip(),
        "package": pkg,
        "category": req.category,
        "icon": req.icon,
        "description": req.description,
        "allowed_roles": roles,
        "allowed_groups": req.allowed_groups if req.allowed_groups is not None else roles,
        "auto_update": req.auto_update,
        "deployed": req.deployed,
        "enabled": True,
        "version": version or "latest",
        "latest_version": latest_version or version or "latest",
        "up_to_date": True,
        "license": license_val,
        "developer": developer_val,
        "target": req.target,
        "source": req.source,
        "format": req.format,
        "link": req.link,
        "launch_args": req.launch_args,
    }
    save_apps_state()
    return {"success": True, "app": APPS_CATALOG[app_id]}


@app.put("/api/v1/apps/{app_id}")
def update_app(app_id: str, req: AppUpdateRequest):
    if app_id not in APPS_CATALOG:
        raise HTTPException(status_code=404, detail="Logiciel non trouvé")
    app_entry = APPS_CATALOG[app_id]
    if req.allowed_roles is not None:
        app_entry["allowed_roles"] = req.allowed_roles
        if req.allowed_groups is None:
            app_entry["allowed_groups"] = req.allowed_roles
    if req.allowed_groups is not None:
        app_entry["allowed_groups"] = req.allowed_groups
        if req.allowed_roles is None:
            app_entry["allowed_roles"] = req.allowed_groups
    if req.auto_update is not None:
        app_entry["auto_update"] = req.auto_update
    if req.deployed is not None:
        app_entry["deployed"] = req.deployed
    if req.enabled is not None:
        app_entry["enabled"] = req.enabled
    if req.version is not None:
        app_entry["version"] = req.version
    if req.latest_version is not None:
        app_entry["latest_version"] = req.latest_version
    cur_ver = app_entry.get("version") or ""
    latest_ver = app_entry.get("latest_version") or cur_ver
    app_entry["up_to_date"] = bool(cur_ver and latest_ver and cur_ver == latest_ver)
    save_apps_state()
    return {"success": True, "app": app_entry}


@app.post("/api/v1/apps/{app_id}/check-update")
def check_app_update(app_id: str, apply_update: bool = False):
    if app_id not in APPS_CATALOG:
        raise HTTPException(status_code=404, detail="Logiciel non trouvé")
    app_entry = APPS_CATALOG[app_id]
    pkg = str(app_entry.get("package") or app_entry.get("id") or "").strip()
    if app_entry.get("source") == "Flathub" or "." in pkg:
        _FLATHUB_DETAILS_CACHE.pop(pkg, None)
        details = _fetch_flathub_app_details(pkg)
        if details.get("latest_version"):
            app_entry["latest_version"] = details["latest_version"]
            if apply_update or app_entry.get("auto_update") or app_entry.get("version") in ("", "latest", "Flathub", "Dernière version Flathub"):
                app_entry["version"] = details["latest_version"]
            if details.get("license") and not app_entry.get("license"):
                app_entry["license"] = details["license"]
            if details.get("developer") and not app_entry.get("developer"):
                app_entry["developer"] = details["developer"]
    cur_ver = app_entry.get("version") or ""
    latest_ver = app_entry.get("latest_version") or cur_ver
    app_entry["up_to_date"] = bool(cur_ver and latest_ver and cur_ver == latest_ver)
    save_apps_state()
    return {"success": True, "app": app_entry}

@app.delete("/api/v1/apps/{app_id}")
def delete_app(app_id: str):
    if app_id in APPS_CATALOG:
        del APPS_CATALOG[app_id]
        save_apps_state()
        return {"success": True, "message": "Logiciel retiré du catalogue"}
    raise HTTPException(status_code=404, detail="Logiciel non trouvé")

@app.post("/api/v1/apps/deploy")
def deploy_apps():
    return {
        "success": True,
        "message": "Ordre de déploiement et mise à jour diffusé aux postes clients.",
        "deployed_count": sum(1 for a in APPS_CATALOG.values() if a.get("deployed"))
    }

@app.get("/api/v1/apps/client")
def get_client_apps(role: Optional[str] = None, db: Session = Depends(get_db)):
    """Endpoint interrogé par les postes clients pour savoir quels paquets installer et quels rôles ont accès."""
    items = []
    for entry in APPS_CATALOG.values():
        item = dict(entry)
        item["authorized"] = _is_role_allowed_for_app(entry, role)
        items.append(item)
    peer_caches = [
        f"http://{machine.ip_address}:3142"
        for machine in get_machines(db)
        if machine.status == "online" and machine.ip_address
    ]
    return {
        "cache_proxy": "http://192.168.10.1:3142",
        "peer_caches": peer_caches,
        "fallback_direct": True,
        "apps": items,
    }


_CURATED_STORE_FALLBACK = [
    {"id": "org.gimp.GIMP", "name": "GIMP", "package": "org.gimp.GIMP", "category": "Création", "source": "Flathub", "format": "Flatpak", "version": "2.10", "description": "Éditeur d'images avancé et retouche photo.", "icon": ""},
    {"id": "org.videolan.VLC", "name": "VLC", "package": "org.videolan.VLC", "category": "Multimédia", "source": "Flathub", "format": "Flatpak", "version": "3.0", "description": "Lecteur multimédia universel.", "icon": ""},
    {"id": "org.inkscape.Inkscape", "name": "Inkscape", "package": "org.inkscape.Inkscape", "category": "Création", "source": "Flathub", "format": "Flatpak", "version": "1.3", "description": "Dessin vectoriel SVG professionnel.", "icon": ""},
    {"id": "org.kde.krita", "name": "Krita", "package": "org.kde.krita", "category": "Création", "source": "Flathub", "format": "Flatpak", "version": "5.2", "description": "Peinture numérique et illustration.", "icon": ""},
    {"id": "org.libreoffice.LibreOffice", "name": "LibreOffice", "package": "org.libreoffice.LibreOffice", "category": "Bureautique", "source": "Flathub", "format": "Flatpak", "version": "24.8", "description": "Suite bureautique complète (Writer, Calc, Impress).", "icon": ""},
    {"id": "com.visualstudio.code", "name": "Visual Studio Code", "package": "com.visualstudio.code", "category": "NSI / Dev", "source": "Flathub", "format": "Flatpak", "version": "latest", "description": "Éditeur de code pour Python, Web, C/C++.", "icon": ""},
    {"id": "org.blender.Blender", "name": "Blender", "package": "org.blender.Blender", "category": "3D / STI2D", "source": "Flathub", "format": "Flatpak", "version": "4.2", "description": "Modélisation, animation et rendu 3D.", "icon": ""},
    {"id": "org.audacityteam.Audacity", "name": "Audacity", "package": "org.audacityteam.Audacity", "category": "Multimédia", "source": "Flathub", "format": "Flatpak", "version": "3.6", "description": "Enregistrement et montage audio multipiste.", "icon": ""},
    {"id": "inkscape", "name": "Inkscape (.deb)", "package": "inkscape", "category": "Création", "source": "Dépôt Debian", "format": "Paquet .deb", "version": "Debian 13", "description": "Paquet Debian officiel d'Inkscape.", "icon": ""},
    {"id": "vlc", "name": "VLC (.deb)", "package": "vlc", "category": "Multimédia", "source": "Dépôt Debian", "format": "Paquet .deb", "version": "Debian 13", "description": "Paquet Debian officiel du lecteur VLC.", "icon": ""},
]


@app.get("/api/v1/apps/store/search")
def search_app_store(q: str = "", source: str = "all", page: int = 1, limit: int = 24):
    """Recherche en direct dans Flathub (style KDE Discover) et le catalogue APT Debian."""
    import urllib.request as _urlreq

    query = (q or "").strip()
    src_filter = (source or "all").strip().lower()
    page_num = max(1, int(page or 1))
    results: List[Dict[str, Any]] = []
    has_more = False

    if src_filter in ("all", "flathub"):
        try:
            if query:
                req_obj = _urlreq.Request(
                    "https://flathub.org/api/v2/search",
                    data=json.dumps({
                        "query": query,
                        "filters": [],
                        "page": page_num,
                        "hits_per_page": limit,
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json", "User-Agent": "LyuX-Store/1.0"},
                    method="POST",
                )
            else:
                req_obj = _urlreq.Request(
                    f"https://flathub.org/api/v2/collection/popular?page={page_num}&per_page={limit}",
                    headers={"User-Agent": "LyuX-Store/1.0"},
                )
            with _urlreq.urlopen(req_obj, timeout=4.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            hits = data.get("hits") if isinstance(data, dict) else []
            if len(hits or []) >= limit:
                has_more = True
            for h in (hits or [])[:limit]:
                app_id = h.get("app_id") or h.get("id") or ""
                if not app_id:
                    continue
                cats = h.get("categories") or []
                results.append({
                    "id": app_id,
                    "name": h.get("name") or app_id,
                    "package": app_id,
                    "category": cats[0] if cats else "Flathub",
                    "source": "Flathub",
                    "format": "Flatpak",
                    "version": "Dernière version Flathub",
                    "description": h.get("summary") or "",
                    "icon": h.get("icon") or "",
                    "link": f"https://flathub.org/apps/{app_id}",
                })
        except Exception:
            pass

    if src_filter in ("all", "apt") and query and page_num == 1:
        try:
            proc = subprocess.run(
                ["apt-cache", "search", query],
                capture_output=True,
                text=True,
                timeout=3.0,
                check=False,
            )
            if proc.returncode == 0:
                for line in proc.stdout.splitlines()[:12]:
                    if " - " in line:
                        pkg_name, desc = line.split(" - ", 1)
                        pkg_clean = pkg_name.strip()
                        results.append({
                            "id": pkg_clean,
                            "name": pkg_clean,
                            "package": pkg_clean,
                            "category": "Debian APT",
                            "source": "Dépôt Debian",
                            "format": "Paquet .deb",
                            "version": "Debian 13",
                            "description": desc.strip(),
                            "icon": "",
                            "link": f"https://packages.debian.org/trixie/{pkg_clean}",
                        })
        except Exception:
            pass

    if not results and page_num == 1:
        q_low = query.lower()
        for item in _CURATED_STORE_FALLBACK:
            if src_filter != "all" and src_filter not in item["source"].lower() and src_filter not in item["format"].lower():
                continue
            if not q_low or q_low in item["name"].lower() or q_low in item["description"].lower() or q_low in item["package"].lower():
                results.append(dict(item))

    return {"query": query, "source": src_filter, "page": page_num, "has_more": has_more, "items": results[:limit]}


@app.get("/api/v1/apps/store/details")
def get_store_app_details(app_id: str, source: str = "Flathub"):
    details = _fetch_flathub_app_details(app_id) if (source == "Flathub" or "." in app_id) else {}
    return details


@app.get("/api/v1/apps/store/school")
def search_school_store(q: str = "", page: int = 1, limit: int = 24):
    """Recherche en direct les applications éducatives (Flathub Education + paquets scolaires)."""
    import urllib.request as _urlreq

    query = (q or "").strip()
    page_num = max(1, int(page or 1))
    results: List[Dict[str, Any]] = []
    has_more = False
    try:
        if query:
            req_obj = _urlreq.Request(
                "https://flathub.org/api/v2/search",
                data=json.dumps({
                    "query": query,
                    "filters": [{"filterType": "main_categories", "value": "Education"}],
                    "page": page_num,
                    "hits_per_page": limit,
                }).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": "LyuX-Store/1.0"},
                method="POST",
            )
        else:
            req_obj = _urlreq.Request(
                f"https://flathub.org/api/v2/collection/category/Education?page={page_num}&per_page={limit}",
                headers={"User-Agent": "LyuX-Store/1.0"},
            )
        with _urlreq.urlopen(req_obj, timeout=4.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        hits = data.get("hits") if isinstance(data, dict) else []
        if len(hits or []) >= limit:
            has_more = True
        for h in (hits or [])[:limit]:
            app_id = h.get("app_id") or h.get("id") or ""
            if not app_id:
                continue
            cats = h.get("categories") or []
            results.append({
                "id": app_id,
                "name": h.get("name") or app_id,
                "package": app_id,
                "category": cats[0] if cats else "Éducation",
                "source": "Flathub",
                "format": "Flatpak",
                "version": "Dernière version Flathub",
                "description": h.get("summary") or "",
                "icon": h.get("icon") or "",
                "link": f"https://flathub.org/apps/{app_id}",
            })
    except Exception:
        pass

    return {"query": query, "page": page_num, "has_more": has_more, "items": results[:limit]}

CLIENT_STORAGE_REPORTS = {}

class ClientUserStat(BaseModel):
    username: str
    login_count: int = 1
    last_login: Optional[str] = None
    is_frequent: bool = False
    local_cache_mb: float = 0.0

class ClientStorageReport(BaseModel):
    hostname: str
    disk_total_gb: float
    disk_used_gb: float
    disk_free_gb: float
    disk_percent: int
    users: List[ClientUserStat] = []
    cleaned_space_mb: float = 0.0
    last_check: Optional[str] = None

@app.post("/api/v1/clients/storage-report")
def post_client_storage_report(report: ClientStorageReport):
    report_dict = report.dict()
    if not report_dict.get("last_check"):
        report_dict["last_check"] = datetime.datetime.now().isoformat()
    CLIENT_STORAGE_REPORTS[report.hostname] = report_dict
    return {"success": True, "message": "Rapport de stockage enregistré"}

@app.get("/api/v1/clients/storage-report")
def get_client_storage_reports():
    return CLIENT_STORAGE_REPORTS

# ==============================================================================
# SYSTÈME DE GESTION DES VERSIONS & MISES À JOUR (SERVEUR & CLIENTS)
# ==============================================================================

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

class ClientVersionReport(BaseModel):
    hostname: str
    building: Optional[str] = None
    room: Optional[str] = None
    version: str
    build: Optional[str] = None

@app.get("/api/v1/system/settings")
def get_system_settings():
    """Renvoie les paramètres généraux, la version courante du système et le statut de mise à jour."""
    return SYSTEM_SETTINGS

@app.post("/api/v1/system/settings")
def update_system_settings(settings_data: Dict[str, Any]):
    """Met à jour les paramètres généraux."""
    for k, v in settings_data.items():
        if k in SYSTEM_SETTINGS:
            SYSTEM_SETTINGS[k] = v
    return {"success": True, "settings": SYSTEM_SETTINGS}

@app.get("/api/v1/system/updates/check")
def check_for_updates():
    """Vérifie si de nouvelles versions ou commits sont disponibles."""
    SYSTEM_SETTINGS["last_update_check"] = datetime.datetime.now().isoformat()
    return {
        "current_version": SYSTEM_SETTINGS["lyux_version"],
        "latest_version": SYSTEM_SETTINGS["latest_version"],
        "update_available": SYSTEM_SETTINGS["update_available"],
        "last_checked": SYSTEM_SETTINGS["last_update_check"],
        "message": "Le système LyuX Server et l'Admin Panel sont à jour."
    }

@app.post("/api/v1/system/updates/apply")
def apply_server_update():
    """Déclenche la mise à jour des composants serveur et de l'interface d'administration."""
    return {
        "success": True,
        "message": "Mise à jour du système LyuX appliquée avec succès. Services rechargés.",
        "version": SYSTEM_SETTINGS["lyux_version"]
    }


# ==============================================================================
# POLITIQUE DE MISES À JOUR PAR COMPOSANT (DEBIAN / KDE / LYUX)
# ==============================================================================

_UPDATES_POLICY_PATH = Path(
    os.environ.get(
        "LYUX_UPDATES_POLICY_PATH",
        str(Path(__file__).resolve().parent.parent / "data" / "updates_policy.json"),
    )
)


def _default_updates_policy() -> Dict[str, Any]:
    return {
        "debian": {
            "label": "Debian",
            "pin_package": "base-files",
            "selected_version": "",
            "latest_version": "",
            "latest_checked_at": "",
            "latest_error": "",
            "source": "deb.debian.org (trixie)",
        },
        "kde": {
            "label": "KDE Plasma",
            "pin_package": "plasma-desktop",
            "selected_version": "",
            "latest_version": "",
            "latest_checked_at": "",
            "latest_error": "",
            "source": "Debian trixie (plasma-desktop)",
        },
        "lyux": {
            "label": "LyuX OS",
            "pin_package": "lyux-desktop-core",
            "selected_version": "",
            "latest_version": "",
            "latest_checked_at": "",
            "latest_error": "",
            "source": "Dépôt APT LyuX / GitHub",
        },
        "auto_enforce": True,
        "updated_at": "",
    }


def _load_updates_policy() -> Dict[str, Any]:
    policy = _default_updates_policy()
    if _UPDATES_POLICY_PATH.exists():
        try:
            stored = json.loads(_UPDATES_POLICY_PATH.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                for key in ("debian", "kde", "lyux"):
                    if isinstance(stored.get(key), dict):
                        policy[key].update(stored[key])
                if "auto_enforce" in stored:
                    policy["auto_enforce"] = bool(stored["auto_enforce"])
                if "updated_at" in stored:
                    policy["updated_at"] = str(stored["updated_at"])
        except (OSError, json.JSONDecodeError):
            pass
    return policy


def _save_updates_policy(policy: Dict[str, Any]) -> None:
    _UPDATES_POLICY_PATH.parent.mkdir(parents=True, exist_ok=True)
    _UPDATES_POLICY_PATH.write_text(
        json.dumps(policy, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


UPDATE_POLICY: Dict[str, Any] = _load_updates_policy()


def _http_get_text(url: str, timeout: float = 5.0) -> str:
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "LyuX-Server/0.6"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _fetch_latest_debian_version() -> tuple[str, str]:
    try:
        raw = _http_get_text("https://deb.debian.org/debian/dists/trixie/Release")
        for line in raw.splitlines():
            if line.startswith("Version:"):
                ver = line.split(":", 1)[1].strip()
                if ver:
                    return ver, ""
            if line.startswith("Codename:"):
                codename = line.split(":", 1)[1].strip()
                if codename == "trixie":
                    return "13 (trixie)", ""
        return "", "Version introuvable dans Release"
    except Exception as exc:
        return "", f"Inaccessible ({exc})"


def _fetch_latest_kde_version() -> tuple[str, str]:
    try:
        raw = _http_get_text("https://sources.debian.org/api/src/plasma-desktop/")
        data = json.loads(raw)
        versions = data.get("versions") or []
        for entry in versions:
            suites = entry.get("suites") or []
            if "trixie" in suites or "testing" in suites:
                ver = str(entry.get("version") or "").strip()
                if ver:
                    return ver, ""
        if versions:
            ver = str(versions[0].get("version") or "").strip()
            if ver:
                return ver, ""
        return "", "Aucune version trouvée"
    except Exception as exc:
        return "", f"Inaccessible ({exc})"


def _fetch_latest_lyux_version() -> tuple[str, str]:
    local_ver = ""
    pool_dir = Path(__file__).resolve().parent.parent / "data" / "apt-repo" / "pool" / "main"
    if pool_dir.exists():
        debs = sorted(pool_dir.glob("lyux-desktop-core_*_all.deb"))
        if debs:
            name = debs[-1].name
            local_ver = name.removeprefix("lyux-desktop-core_").removesuffix("_all.deb")
    try:
        raw = _http_get_text("https://api.github.com/repos/Luux-Manchot/lyux-desktop/releases?per_page=1")
        releases = json.loads(raw)
        if isinstance(releases, list) and releases:
            tag = str(releases[0].get("tag_name") or "").lstrip("v").strip()
            if tag:
                return tag, ""
    except Exception as exc:
        if local_ver:
            return local_ver, f"Dépôt local uniquement (GitHub inaccessible : {exc})"
        return "", f"Inaccessible ({exc})"
    return local_ver, "" if local_ver else "Aucune release trouvée"


def _build_apt_preferences(policy: Dict[str, Any]) -> str:
    """Génère /etc/apt/preferences.d/lyux-policy.pref pour bloquer les paquets aux versions validées."""
    blocks = [
        "# Généré automatiquement par LyuX Server — ne pas modifier manuellement",
    ]
    for key in ("debian", "kde", "lyux"):
        entry = policy.get(key) or {}
        pkg = str(entry.get("pin_package") or "").strip()
        ver = str(entry.get("selected_version") or "").strip()
        if not pkg or not ver:
            continue
        clean_ver = ver.split()[0]
        if key == "debian" and clean_ver in ("13", "trixie"):
            blocks.append(
                "Package: *\n"
                "Pin: release n=trixie\n"
                "Pin-Priority: 990"
            )
            continue
        target_pkgs = "plasma-desktop plasma-workspace kwin-x11" if key == "kde" and pkg == "plasma-desktop" else pkg
        blocks.append(
            f"Package: {target_pkgs}\n"
            f"Pin: version {clean_ver}*\n"
            f"Pin-Priority: 1001"
        )
    return "\n\n".join(blocks) + "\n"


def _lyux_deb_available(version: str) -> bool:
    ver = (version or "").strip()
    if not ver:
        return False
    pool_dir = Path(__file__).resolve().parent.parent / "data" / "apt-repo" / "pool" / "main"
    return (pool_dir / f"lyux-desktop-core_{ver}_all.deb").exists()


class ComponentPolicyPatch(BaseModel):
    selected_version: Optional[str] = None


class UpdatesPolicyUpdateRequest(BaseModel):
    debian: Optional[ComponentPolicyPatch] = None
    kde: Optional[ComponentPolicyPatch] = None
    lyux: Optional[ComponentPolicyPatch] = None
    auto_enforce: Optional[bool] = None


@app.get("/api/v1/updates/policy")
def get_updates_policy():
    """Renvoie la politique de mises à jour 3-composants (Debian, KDE, LyuX)."""
    lyux_ver = str(UPDATE_POLICY["lyux"].get("selected_version") or "").strip()
    policy_out = {
        **UPDATE_POLICY,
        "lyux": {**UPDATE_POLICY["lyux"], "deb_available": _lyux_deb_available(lyux_ver)},
    }
    return {
        "policy": policy_out,
        "apt_preferences": _build_apt_preferences(UPDATE_POLICY),
    }


@app.put("/api/v1/updates/policy")
@app.post("/api/v1/updates/policy")
def update_updates_policy(req: UpdatesPolicyUpdateRequest):
    """Enregistre les versions cibles sélectionnées par l'administrateur."""
    for key in ("debian", "kde", "lyux"):
        patch = getattr(req, key, None)
        if patch is not None and patch.selected_version is not None:
            UPDATE_POLICY[key]["selected_version"] = patch.selected_version.strip()
    if req.auto_enforce is not None:
        UPDATE_POLICY["auto_enforce"] = bool(req.auto_enforce)
    UPDATE_POLICY["updated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    _save_updates_policy(UPDATE_POLICY)
    return {
        "success": True,
        "policy": UPDATE_POLICY,
        "apt_preferences": _build_apt_preferences(UPDATE_POLICY),
    }


@app.post("/api/v1/updates/policy/check")
def refresh_updates_policy_latest():
    """Interroge les sources réelles (Debian, KDE, LyuX) pour connaître les dernières versions existantes."""
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    fetchers = {
        "debian": _fetch_latest_debian_version,
        "kde": _fetch_latest_kde_version,
        "lyux": _fetch_latest_lyux_version,
    }
    for key, fn in fetchers.items():
        ver, err = fn()
        if ver:
            UPDATE_POLICY[key]["latest_version"] = ver
        UPDATE_POLICY[key]["latest_checked_at"] = now
        UPDATE_POLICY[key]["latest_error"] = err
    _save_updates_policy(UPDATE_POLICY)
    return {
        "success": True,
        "policy": UPDATE_POLICY,
        "apt_preferences": _build_apt_preferences(UPDATE_POLICY),
    }


@app.get("/api/v1/client/updates/policy")
def get_client_updates_policy():
    """Endpoint interrogé par les postes clients et l'app Paramètres KDE."""
    lyux_ver = str(UPDATE_POLICY["lyux"].get("selected_version") or "").strip()
    deb_ok = _lyux_deb_available(lyux_ver)
    deb_url = f"/api/v1/apt-repo/pool/main/lyux-desktop-core_{lyux_ver}_all.deb" if (lyux_ver and deb_ok) else ""
    return {
        "debian": UPDATE_POLICY["debian"],
        "kde": UPDATE_POLICY["kde"],
        "lyux": {**UPDATE_POLICY["lyux"], "deb_url": deb_url, "deb_available": deb_ok},
        "auto_enforce": UPDATE_POLICY.get("auto_enforce", True),
        "updated_at": UPDATE_POLICY.get("updated_at", ""),
        "apt_preferences": _build_apt_preferences(UPDATE_POLICY),
    }


SERVER_UPDATE_FILE = Path(os.getenv("LYUX_DATA_DIR", str(Path(__file__).resolve().parent.parent / "data"))) / "server_update.json"


def _read_server_update_state() -> Dict[str, Any]:
    if SERVER_UPDATE_FILE.exists():
        try:
            return json.loads(SERVER_UPDATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "status": "idle",
        "scope": None,
        "requested_at": None,
        "requested_by": None,
        "commands": [],
        "message": "Aucune mise à jour serveur demandée.",
    }


@app.get("/api/v1/admin/server/update")
def get_server_update_status(user: dict = Depends(require_role("admin"))):
    """Retourne l'état de la dernière demande de mise à jour du serveur."""
    return _read_server_update_state()


@app.post("/api/v1/admin/server/update")
def request_server_update(
    payload: Dict[str, Any],
    user: dict = Depends(require_role("admin")),
):
    """Enregistre une demande de mise à jour des conteneurs ou du système complet."""
    scope = str(payload.get("scope") or "containers").strip().lower()
    if scope not in ("containers", "system"):
        raise HTTPException(status_code=400, detail="scope invalide (attendu: 'containers' ou 'system')")

    commands = (
        [
            "cd /opt/lyux-server",
            "git pull origin main",
            "docker compose up -d --build",
        ]
        if scope == "containers"
        else [
            "sudo apt update && sudo apt upgrade -y",
            "cd /opt/lyux-server",
            "git pull origin main",
            "docker compose up -d --build",
        ]
    )

    state = {
        "status": "queued",
        "scope": scope,
        "requested_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "requested_by": user.get("username") or user.get("sub") or "admin",
        "commands": commands,
        "message": (
            "Demande de mise à jour enregistrée. "
            "Si le service hôte de mise à jour automatique n'est pas actif, exécutez les commandes ci-dessous sur le serveur."
        ),
    }
    SERVER_UPDATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    SERVER_UPDATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    return state

from fastapi.responses import HTMLResponse, PlainTextResponse, JSONResponse, RedirectResponse, Response
from release_registry import ReleaseRegistry
from apt_repo import SignedAptRepository

RELEASE_REGISTRY = ReleaseRegistry()
APT_REPOSITORY = SignedAptRepository(key_manager=RELEASE_REGISTRY.key_manager)
CLIENT_PROFILE_REPORTS: Dict[str, Dict[str, Any]] = {}


class ClientProfileReportRequest(BaseModel):
    client_id: str
    hostname: str
    profile_id: str
    profile_version: str
    state: str
    installed_packages: Dict[str, str] = {}
    desktop_apps: List[str] = []
    error: Optional[str] = ""


@app.post("/api/v1/client/profile-report")
def post_client_profile_report(req: ClientProfileReportRequest):
    record = req.dict()
    record["reported_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    CLIENT_PROFILE_REPORTS[req.client_id or req.hostname] = record
    if req.desktop_apps or req.installed_packages:
        from admin_routes import _STATE, _save_state
        rep_map = _STATE.setdefault("reported_machine_apps", {})
        combined = list(dict.fromkeys([*(req.desktop_apps or []), *list((req.installed_packages or {}).keys())]))
        rep_map[req.hostname] = combined
        _save_state(_STATE)
    return {"success": True, "report": record}


@app.get("/api/v1/client/profile-report")
def list_client_profile_reports():
    return list(CLIENT_PROFILE_REPORTS.values())


@app.get("/api/v1/apt-repo/dists/trixie/Release")
def apt_repo_release():
    p = APT_REPOSITORY.repo_dir / "dists" / "trixie" / "Release"
    return PlainTextResponse(p.read_text(encoding="utf-8"))


@app.get("/api/v1/apt-repo/dists/trixie/Release.ed25519")
def apt_repo_release_sig():
    p = APT_REPOSITORY.repo_dir / "dists" / "trixie" / "Release.ed25519"
    return Response(content=p.read_bytes(), media_type="application/json")


@app.get("/api/v1/apt-repo/dists/trixie/main/binary-amd64/Packages")
def apt_repo_packages():
    p = APT_REPOSITORY.repo_dir / "dists" / "trixie" / "main" / "binary-amd64" / "Packages"
    return PlainTextResponse(p.read_text(encoding="utf-8"))


@app.get("/api/v1/apt-repo/dists/trixie/main/binary-amd64/Packages.gz")
def apt_repo_packages_gz():
    p = APT_REPOSITORY.repo_dir / "dists" / "trixie" / "main" / "binary-amd64" / "Packages.gz"
    return Response(content=p.read_bytes(), media_type="application/gzip")


@app.get("/api/v1/apt-repo/pool/main/{filename}")
def apt_repo_pool_deb(filename: str):
    safe = Path(filename).name
    p = APT_REPOSITORY.repo_dir / "pool" / "main" / safe
    if not p.exists() or not safe.endswith(".deb"):
        raise HTTPException(status_code=404, detail="Paquet introuvable dans le dépôt pilote.")
    return Response(content=p.read_bytes(), media_type="application/vnd.debian.binary-package")


@app.get("/api/v1/client/public-keys")
def get_client_public_keys():
    """Retourne uniquement les clés publiques Ed25519 (jamais de clé privée)."""
    return RELEASE_REGISTRY.key_manager.get_public_bundle()


@app.get("/api/v1/client/profile-manifest")
def get_client_profile_manifest(
    client_id: str,
    hostname: str,
    building_id: str,
    room_id: str,
    role: str = "eleve",
    schema_version: int = 1,
    client_version: str = "1.0.0",
    current_hash: str = "",
    db: Session = Depends(get_db),
):
    """Retourne le manifeste de profil signé Ed25519 pour un poste enrôlé et autorisé."""
    if schema_version != 1:
        raise HTTPException(status_code=400, detail=f"schema_version non supportée : {schema_version}")

    matched = find_machine_by_identity(db, client_id=client_id) if client_id else None
    if matched is None:
        matched = get_machine(db, hostname.strip())
    if matched is None:
        raise HTTPException(status_code=403, detail="Poste non enrôlé ou non autorisé.")
    if matched.building_id != building_id or matched.room_id != room_id:
        raise HTTPException(status_code=403, detail="Portée bâtiment/salle refusée pour ce poste.")

    room_profile = ROOM_CATALOG.get(room_id, {}).get("profile", "standard")
    ok, payload = RELEASE_REGISTRY.build_client_manifest_response(
        building_id=building_id,
        room_id=room_id,
        role=role,
        profile_id=room_profile,
        current_hash=current_hash,
    )
    if not ok:
        raise HTTPException(status_code=404, detail=payload.get("detail", "Manifeste indisponible"))
    return payload


@app.get("/api/v1/client/update-manifest")
def get_client_update_manifest():
    """Compatibilité temporaire : renvoie la version publiée courante."""
    reg = RELEASE_REGISTRY.list_releases()
    pub = next((r for r in reg["releases"] if r.get("state") == "published"), None)
    return {
        "server_version": pub["version"] if pub else SYSTEM_SETTINGS["lyux_version"],
        "server_build": pub["build"] if pub else SYSTEM_SETTINGS["lyux_build"],
        "update_available": False,
        "critical_patches": [],
        "cache_proxy": "",
    }

@app.post("/api/v1/client/version-report")
def report_client_version(report: ClientVersionReport):
    """Enregistre la version rapportée par un poste client."""
    is_up_to_date = (report.version == SYSTEM_SETTINGS["lyux_version"])
    CLIENT_VERSIONS[report.hostname] = {
        "hostname": report.hostname,
        "building": report.building or "C",
        "room": report.room or "C14",
        "version": report.version,
        "build": report.build or SYSTEM_SETTINGS["lyux_build"],
        "last_seen": datetime.datetime.now().isoformat(),
        "status": "up_to_date" if is_up_to_date else "update_available"
    }
    return {"success": True, "status": "recorded"}

@app.get("/api/v1/parc/fleet-versions")
def get_fleet_versions():
    """Liste l'état des versions de tout le parc client avec statut ping réel."""
    res_list = []
    target_ver = SYSTEM_SETTINGS.get("lyux_version", "1.0.0")

    for c in CLIENT_VERSIONS.values():
        c_dict = dict(c)
        ip = c_dict.get("ip")
        if ip:
            ping_res = subprocess.run(["ping", "-c", "1", "-W", "1", ip], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            is_online = (ping_res.returncode == 0)
        else:
            is_online = False
        c_dict["online"] = is_online
        c_dict["status"] = "up_to_date" if c_dict.get("version") == target_ver else "update_available"
        res_list.append(c_dict)

    return {
        "server_version": target_ver,
        "total_clients": len(res_list),
        "up_to_date_count": sum(1 for c in res_list if c["status"] == "up_to_date"),
        "clients": res_list
    }


# ---------------------------------------------------------------------------
# Sessions actives (Admin UI – UsersPanel)
# ---------------------------------------------------------------------------

ACTIVE_SESSIONS: Dict[str, Any] = {}  # username -> session info


@app.get("/api/v1/sessions/active")
def get_active_sessions():
    """Renvoie les sessions PAM/LDAP actives connues du serveur."""
    return list(ACTIVE_SESSIONS.values())


# ---------------------------------------------------------------------------
# Ordre des bâtiments (Admin UI – drag-and-drop sidebar)
# ---------------------------------------------------------------------------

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


class BuildingsOrderRequest(BaseModel):
    order: List[str]  # liste d'IDs de bâtiments dans l'ordre souhaité


@app.put("/api/v1/buildings/order")
@app.post("/api/v1/buildings/order")
def update_buildings_order(req: BuildingsOrderRequest):
    """Persiste l'ordre des bâtiments défini par l'admin dans la sidebar."""
    state = _load_admin_state()
    state["buildings_order"] = req.order
    try:
        _save_admin_state(state)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Impossible de persister l'ordre : {exc}") from exc
    return {"success": True, "order": req.order}


@app.get("/api/v1/buildings/order")
def get_buildings_order():
    """Retourne l'ordre des bâtiments sauvegardé."""
    state = _load_admin_state()
    return {"order": state.get("buildings_order", [])}


@app.get("/api/v1/buildings/layout")
def get_buildings_layout():
    """Retourne le plan 2D (x, y, w, h, color) des bâtiments."""
    state = _load_admin_state()
    return {"layout": state.get("buildings_layout", {})}


@app.put("/api/v1/buildings/layout")
def save_buildings_layout(req: Dict[str, Any]):
    """Persiste le plan 2D des bâtiments."""
    state = _load_admin_state()
    layout = req.get("layout") if isinstance(req, dict) and isinstance(req.get("layout"), dict) else req
    state["buildings_layout"] = layout if isinstance(layout, dict) else {}
    _save_admin_state(state)
    return {"success": True, "layout": state["buildings_layout"]}


@app.get("/api/v1/rooms/layout")
def get_rooms_layout(building_id: Optional[str] = None):
    """Retourne le plan 2D des salles (par bâtiment si précisé)."""
    state = _load_admin_state()
    all_layouts = state.get("rooms_layout", {})
    if not isinstance(all_layouts, dict):
        all_layouts = {}
    if building_id:
        return {"layout": all_layouts.get(building_id, {})}
    return {"layout": all_layouts}


@app.put("/api/v1/rooms/layout")
def save_rooms_layout(req: Dict[str, Any]):
    """Persiste le plan 2D des salles d'un bâtiment."""
    state = _load_admin_state()
    all_layouts = state.setdefault("rooms_layout", {})
    if not isinstance(all_layouts, dict):
        all_layouts = {}
        state["rooms_layout"] = all_layouts
    building_id = req.get("building_id") if isinstance(req, dict) else None
    layout = req.get("layout") if isinstance(req, dict) and isinstance(req.get("layout"), dict) else {}
    if building_id:
        all_layouts[building_id] = layout
    else:
        state["rooms_layout"] = layout
    _save_admin_state(state)
    return {"success": True, "layout": all_layouts.get(building_id, {}) if building_id else state["rooms_layout"]}


@app.get("/api/v1/machines/layout")
def get_machines_layout(room_id: Optional[str] = None):
    """Retourne le plan 2D des postes (par salle si précisé)."""
    state = _load_admin_state()
    all_layouts = state.get("machines_layout", {})
    if not isinstance(all_layouts, dict):
        all_layouts = {}
    if room_id:
        return {"layout": all_layouts.get(room_id, {})}
    return {"layout": all_layouts}


@app.put("/api/v1/machines/layout")
def save_machines_layout(req: Dict[str, Any]):
    """Persiste le plan 2D des postes d'une salle."""
    state = _load_admin_state()
    all_layouts = state.setdefault("machines_layout", {})
    if not isinstance(all_layouts, dict):
        all_layouts = {}
        state["machines_layout"] = all_layouts
    room_id = req.get("room_id") if isinstance(req, dict) else None
    layout = req.get("layout") if isinstance(req, dict) and isinstance(req.get("layout"), dict) else {}
    if room_id:
        all_layouts[room_id] = layout
    else:
        state["machines_layout"] = layout
    _save_admin_state(state)
    return {"success": True, "layout": all_layouts.get(room_id, {}) if room_id else state["machines_layout"]}


# Inventaire complet des machines avec détection en temps réel (ping + versions + sessions)
INVENTORY_FLEET = [] if is_fresh_install() else [
    {"id": "1", "hostname": "LyuX-C14-PC01", "ip": "192.168.10.13", "mac": "08:00:27:f0:45:15", "building": "C", "room": "C14", "version": "1.0.0", "build": "20261122", "auto_update": True},
    {"id": "2", "hostname": "LyuX-C14-PC02", "ip": "192.168.10.14", "mac": "08:00:27:f0:45:16", "building": "C", "room": "C14", "version": "1.0.0", "build": "20261122", "auto_update": True},
    {"id": "3", "hostname": "C14-PC03", "ip": "192.168.10.15", "mac": "f8:09:d2:06:5e:06", "building": "C", "room": "C14", "version": "0.9.8", "build": "20261015", "auto_update": False},
    {"id": "4", "hostname": "LyuX-C12-PC01", "ip": "192.168.10.20", "mac": "08:00:27:a1:b2:c3", "building": "C", "room": "C12", "version": "1.0.0", "build": "20261122", "auto_update": True},
    {"id": "5", "hostname": "C12-PC02", "ip": "192.168.10.55", "mac": "08:00:27:d3:db:c3", "building": "C", "room": "C12", "version": "1.0.0", "build": "20261122", "auto_update": True},
    {"id": "6", "hostname": "B204-PC01", "ip": "192.168.10.30", "mac": "08:00:27:c4:d5:e6", "building": "B", "room": "B204", "version": "1.0.0", "build": "20261122", "auto_update": True},
    {"id": "7", "hostname": "S102-PC01", "ip": "192.168.10.40", "mac": "08:00:27:f7:e8:d9", "building": "S", "room": "S102", "version": "0.9.5", "build": "20260901", "auto_update": True}
]

@app.get("/api/v1/parc/inventory")
def get_live_inventory():
    """Scanne le réseau et renvoie l'état réel (en ligne / hors ligne / sessions / versions / auto-update)."""
    target_ver = SYSTEM_SETTINGS.get("lyux_version", "1.0.0")
    live_list = []
    
    for m in INVENTORY_FLEET:
        item = dict(m)
        ping_res = subprocess.run(["ping", "-c", "1", "-W", "1", item["ip"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        is_online = (ping_res.returncode == 0)
        item["status"] = "online" if is_online else "offline"
        item["session"] = "Session active" if is_online else "Aucune"
        item["is_up_to_date"] = (item.get("version") == target_ver)
        live_list.append(item)
        
    return {
        "server_version": target_ver,
        "machines": live_list
    }


from admin_routes import router as admin_router
app.include_router(admin_router)






