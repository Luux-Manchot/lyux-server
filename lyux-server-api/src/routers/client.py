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

router = APIRouter(tags=["client"])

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

@router.post("/api/v1/clients/storage-report")
def post_client_storage_report(report: ClientStorageReport):
    report_dict = report.model_dump()
    if not report_dict.get("last_check"):
        report_dict["last_check"] = datetime.datetime.now().isoformat()
    CLIENT_STORAGE_REPORTS[report.hostname] = report_dict
    return {"success": True, "message": "Rapport de stockage enregistré"}

@router.get("/api/v1/clients/storage-report")
def get_client_storage_reports():
    return CLIENT_STORAGE_REPORTS

class ClientVersionReport(BaseModel):
    hostname: str
    building: Optional[str] = None
    room: Optional[str] = None
    version: str
    build: Optional[str] = None

class ClientProfileReportRequest(BaseModel):
    client_id: str
    hostname: str
    profile_id: str
    profile_version: str
    state: str
    installed_packages: Dict[str, str] = {}
    desktop_apps: List[str] = []
    error: Optional[str] = ""


@router.post("/api/v1/client/profile-report")
def post_client_profile_report(req: ClientProfileReportRequest):
    record = req.model_dump()
    record["reported_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    CLIENT_PROFILE_REPORTS[req.client_id or req.hostname] = record
    if req.desktop_apps or req.installed_packages:
        from admin_routes import _STATE, _save_state
        rep_map = _STATE.setdefault("reported_machine_apps", {})
        combined = list(dict.fromkeys([*(req.desktop_apps or []), *list((req.installed_packages or {}).keys())]))
        rep_map[req.hostname] = combined
        _save_state(_STATE)
    return {"success": True, "report": record}


@router.get("/api/v1/client/profile-report")
def list_client_profile_reports():
    return list(CLIENT_PROFILE_REPORTS.values())


@router.get("/api/v1/apt-repo/dists/trixie/Release")
def apt_repo_release():
    p = APT_REPOSITORY.repo_dir / "dists" / "trixie" / "Release"
    return PlainTextResponse(p.read_text(encoding="utf-8"))


@router.get("/api/v1/apt-repo/dists/trixie/Release.ed25519")
def apt_repo_release_sig():
    p = APT_REPOSITORY.repo_dir / "dists" / "trixie" / "Release.ed25519"
    return Response(content=p.read_bytes(), media_type="application/json")


@router.get("/api/v1/apt-repo/dists/trixie/main/binary-amd64/Packages")
def apt_repo_packages():
    p = APT_REPOSITORY.repo_dir / "dists" / "trixie" / "main" / "binary-amd64" / "Packages"
    return PlainTextResponse(p.read_text(encoding="utf-8"))


@router.get("/api/v1/apt-repo/dists/trixie/main/binary-amd64/Packages.gz")
def apt_repo_packages_gz():
    p = APT_REPOSITORY.repo_dir / "dists" / "trixie" / "main" / "binary-amd64" / "Packages.gz"
    return Response(content=p.read_bytes(), media_type="application/gzip")


@router.get("/api/v1/apt-repo/pool/main/{filename}")
def apt_repo_pool_deb(filename: str):
    safe = Path(filename).name
    p = APT_REPOSITORY.repo_dir / "pool" / "main" / safe
    if not p.exists() or not safe.endswith(".deb"):
        raise HTTPException(status_code=404, detail="Paquet introuvable dans le dépôt pilote.")
    return Response(content=p.read_bytes(), media_type="application/vnd.debian.binary-package")


@router.get("/api/v1/client/public-keys")
def get_client_public_keys():
    """Retourne uniquement les clés publiques Ed25519 (jamais de clé privée)."""
    return RELEASE_REGISTRY.key_manager.get_public_bundle()


@router.get("/api/v1/client/profile-manifest")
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


@router.get("/api/v1/client/update-manifest")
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

@router.post("/api/v1/client/version-report")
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

@router.get("/api/v1/parc/fleet-versions")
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

