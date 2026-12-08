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

router = APIRouter(tags=["parc"])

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

@router.get("/api/v1/parc/status")
def get_parc_status():
    return {
        "enrollment_enabled": SYSTEM_SETTINGS.get("enrollment_enabled", True),
        "buildings": list(BUILDINGS_CATALOG.values())
    }

@router.post("/api/v1/parc/enrollment-toggle")
def toggle_parc_enrollment(req: ParcEnrollmentToggle):
    SYSTEM_SETTINGS["enrollment_enabled"] = req.enabled
    return {"success": True, "enrollment_enabled": SYSTEM_SETTINGS["enrollment_enabled"]}

@router.post("/api/v1/parc/enroll")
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
@router.get("/api/v1/buildings")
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

@router.post("/api/v1/buildings")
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

@router.delete("/api/v1/buildings/{building_id}")
def delete_building(building_id: str):
    if building_id in BUILDINGS_CATALOG:
        del BUILDINGS_CATALOG[building_id]
        for r_id, r in list(ROOM_CATALOG.items()):
            if r.get("building_id") == building_id:
                del ROOM_CATALOG[r_id]
        return {"success": True, "message": f"Bâtiment {building_id} supprimé"}
    raise HTTPException(status_code=404, detail="Bâtiment introuvable")

# --- GESTION DES SALLES ---
@router.get("/api/v1/rooms")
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

@router.post("/api/v1/rooms")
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

@router.delete("/api/v1/rooms/{room_id}")
def delete_room(room_id: str):
    if room_id in ROOM_CATALOG:
        del ROOM_CATALOG[room_id]
        return {"success": True, "message": f"Salle {room_id} supprimée"}
    raise HTTPException(status_code=404, detail="Salle introuvable")

# --- GESTION DES MACHINES & PARC ---
@router.get("/api/v1/machines")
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


@router.put("/api/v1/machines/{hostname}/meta")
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

@router.put("/api/v1/machines/{hostname}/move")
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

@router.delete("/api/v1/machines/{hostname}")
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
@router.get("/api/v1/enroll/suggest-hostname")
def suggest_hostname(room_id: str, building_id: Optional[str] = None, db: Session = Depends(get_db)):
    room_clean = room_id.replace(" ", "").upper()
    existing_hostnames = [m.hostname.upper() for m in get_machines(db)]
    num = 1
    while True:
        candidate = f"{room_clean}-PC{num:02d}"
        if candidate not in existing_hostnames and f"LYUX-{candidate}" not in existing_hostnames:
            return {"suggested_hostname": candidate, "available": True, "room_id": room_id}
        num += 1

@router.post("/api/v1/enroll/check-hostname")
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


@router.get("/api/v1/enroll/roles")
def list_enroll_roles():
    return [
        {"id": "eleve", "name": "Poste Élève standard (Kiosk sécurisé + Veyon Client)"},
        {"id": "prof", "name": "Poste Enseignant Principal (Veyon Master + Gestion)"},
    ]


@router.get("/api/v1/enroll/status/{client_id}")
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


@router.post("/api/v1/enroll/client-enroll")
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

@router.post("/api/v1/enroll/generate-otp", response_model=OtpGenerationResponse)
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

@router.post("/api/v1/enroll/validate-otp", response_model=MachineEnrollmentResponse)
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

class BuildingsOrderRequest(BaseModel):
    order: List[str]  # liste d'IDs de bâtiments dans l'ordre souhaité


@router.put("/api/v1/buildings/order")
@router.post("/api/v1/buildings/order")
def update_buildings_order(req: BuildingsOrderRequest):
    """Persiste l'ordre des bâtiments défini par l'admin dans la sidebar."""
    state = _load_admin_state()
    state["buildings_order"] = req.order
    try:
        _save_admin_state(state)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Impossible de persister l'ordre : {exc}") from exc
    return {"success": True, "order": req.order}


@router.get("/api/v1/buildings/order")
def get_buildings_order():
    """Retourne l'ordre des bâtiments sauvegardé."""
    state = _load_admin_state()
    return {"order": state.get("buildings_order", [])}


@router.get("/api/v1/buildings/layout")
def get_buildings_layout():
    """Retourne le plan 2D (x, y, w, h, color) des bâtiments."""
    state = _load_admin_state()
    return {"layout": state.get("buildings_layout", {})}


@router.put("/api/v1/buildings/layout")
def save_buildings_layout(req: Dict[str, Any]):
    """Persiste le plan 2D des bâtiments."""
    state = _load_admin_state()
    layout = req.get("layout") if isinstance(req, dict) and isinstance(req.get("layout"), dict) else req
    state["buildings_layout"] = layout if isinstance(layout, dict) else {}
    _save_admin_state(state)
    return {"success": True, "layout": state["buildings_layout"]}


@router.get("/api/v1/rooms/layout")
def get_rooms_layout(building_id: Optional[str] = None):
    """Retourne le plan 2D des salles (par bâtiment si précisé)."""
    state = _load_admin_state()
    all_layouts = state.get("rooms_layout", {})
    if not isinstance(all_layouts, dict):
        all_layouts = {}
    if building_id:
        return {"layout": all_layouts.get(building_id, {})}
    return {"layout": all_layouts}


@router.put("/api/v1/rooms/layout")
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


@router.get("/api/v1/machines/layout")
def get_machines_layout(room_id: Optional[str] = None):
    """Retourne le plan 2D des postes (par salle si précisé)."""
    state = _load_admin_state()
    all_layouts = state.get("machines_layout", {})
    if not isinstance(all_layouts, dict):
        all_layouts = {}
    if room_id:
        return {"layout": all_layouts.get(room_id, {})}
    return {"layout": all_layouts}


@router.put("/api/v1/machines/layout")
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

@router.get("/api/v1/parc/inventory")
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
