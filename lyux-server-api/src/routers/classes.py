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

router = APIRouter(tags=["classes"])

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


@router.get("/api/v1/classes")
def list_classes(db: Session = Depends(get_db)):
    from admin_routes import _STATE
    from rbac import ensure_rbac_state

    roles_catalog, matrix = ensure_rbac_state(_STATE)
    classes_map = _ensure_classes_state(_STATE)
    all_users = get_all_users(db)
    return [_serialize_class(cls, all_users, roles_catalog, matrix) for cls in classes_map.values()]


@router.post("/api/v1/classes")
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


@router.get("/api/v1/tags")
def list_tags(db: Session = Depends(get_db)):
    from admin_routes import _STATE
    from rbac import ensure_rbac_state

    roles_catalog, matrix = ensure_rbac_state(_STATE)
    tags = _ensure_tags_state(_STATE)
    all_users = get_all_users(db)
    return _serialize_tags(tags, all_users, roles_catalog, matrix)


@router.post("/api/v1/tags")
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


@router.put("/api/v1/tags/{tag_name}")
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


@router.delete("/api/v1/tags/{tag_name}")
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


@router.post("/api/v1/tags/{tag_name}/members")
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


@router.put("/api/v1/classes/{class_id}/tags")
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


@router.post("/api/v1/classes/{class_id}/members")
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


@router.post("/api/v1/classes/assign-teacher")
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


@router.post("/api/v1/classes/subgroups")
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
