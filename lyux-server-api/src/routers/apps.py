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

router = APIRouter(tags=["apps"])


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


@router.get("/api/v1/apps")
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


@router.post("/api/v1/apps")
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


@router.put("/api/v1/apps/{app_id}")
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


@router.post("/api/v1/apps/{app_id}/check-update")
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

@router.delete("/api/v1/apps/{app_id}")
def delete_app(app_id: str):
    if app_id in APPS_CATALOG:
        del APPS_CATALOG[app_id]
        save_apps_state()
        return {"success": True, "message": "Logiciel retiré du catalogue"}
    raise HTTPException(status_code=404, detail="Logiciel non trouvé")

@router.post("/api/v1/apps/deploy")
def deploy_apps():
    return {
        "success": True,
        "message": "Ordre de déploiement et mise à jour diffusé aux postes clients.",
        "deployed_count": sum(1 for a in APPS_CATALOG.values() if a.get("deployed"))
    }

@router.get("/api/v1/apps/client")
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


@router.get("/api/v1/apps/store/search")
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


@router.get("/api/v1/apps/store/details")
def get_store_app_details(app_id: str, source: str = "Flathub"):
    details = _fetch_flathub_app_details(app_id) if (source == "Flathub" or "." in app_id) else {}
    return details


@router.get("/api/v1/apps/store/school")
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
