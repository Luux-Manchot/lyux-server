import datetime
import json
import os
import re
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import admin as _admin
from .admin import (
    APPROVED_PACKAGES,
    APPROVED_THEMES,
    APPROVED_THEME_IDS,
    APPROVED_THEME_IDS_BY_KIND,
    DEFAULT_KDE_ACCESS,
    DEFAULT_KIOSK_RESTRICTIONS,
    DEFAULT_LOGIN_THEMES,
    DEFAULT_PROFILES,
    RESOLUTION_LAYERS,
    User,
    _get_main_module,
    _require_admin,
    _require_auth,
    _require_permission,
    _save_state,
    crud,
    ensure_desktop_policy,
    ensure_profiles_state,
    ensure_themes_catalog,
    get_db,
    normalize_role_id,
    normalize_user_roles,
    record_profile_audit,
    resolve_effective_profile,
)

router = APIRouter()

class ProfileUpsertPayload(BaseModel):
    id: str
    name: str
    description: str = ""
    scope: str = "group"
    kiosk_locked: bool = False
    packages: List[str] = []
    desktop_theme: str = "lyux-ocean"
    desktop_theme_policy: str = "choice"
    login_theme: str = "lyux-sddm"
    login_theme_policy: str = "locked"
    lock_theme: str = "lyux-lock-default"
    lock_policy: str = "locked"
    desktop_defaults: Dict[str, Any] = {}
    defaults_version: int = 1


class UserPreferencesPayload(BaseModel):
    desktop_theme: Optional[str] = None


class ProfileAssignPayload(BaseModel):
    target_type: str  # global | role | group | user | machine
    target_id: str
    profile_id: str


class ProfilePreviewPayload(BaseModel):
    profile_id: str
    desktop_theme: Optional[str] = None
    packages: Optional[List[str]] = None
    kiosk_locked: Optional[bool] = None
    target_type: str = "global"
    target_id: str = "*"


class ProfilePilotPayload(BaseModel):
    profile_id: str
    target_type: str = "machine"  # machine | group
    target_id: str


def _compute_known_desktop_apps(profiles: Dict[str, Any], state: Dict[str, Any]) -> List[Dict[str, str]]:
    """Construit la liste des applications réellement présentes/déployées sur les postes."""
    seen: Dict[str, Dict[str, str]] = {}
    base_apps = [
        ("firefox-esr", "Firefox ESR", "Système LyuX (Preseed)"),
        ("libreoffice-writer", "LibreOffice Writer", "Système LyuX (Preseed)"),
        ("libreoffice-calc", "LibreOffice Calc", "Système LyuX (Preseed)"),
        ("org.kde.dolphin", "Dolphin (Fichiers)", "KDE Plasma"),
        ("org.kde.konsole", "Konsole (Terminal)", "KDE Plasma"),
    ]
    for app_id, label, src in base_apps:
        seen[app_id] = {"id": app_id, "label": label, "source": src}

    for prof in profiles.values():
        for pkg in (prof.get("packages") or []):
            pid = str(pkg).strip()
            if pid and pid not in seen:
                seen[pid] = {"id": pid, "label": pid, "source": f"Profil « {prof.get('name', prof.get('id'))} »"}

    for rep in (state.get("reported_machine_apps") or {}).values():
        if isinstance(rep, list):
            for app_id in rep:
                aid = str(app_id).strip()
                if aid and aid not in seen:
                    seen[aid] = {"id": aid, "label": aid, "source": "Détectée sur un poste"}
    return list(seen.values())


@router.get("/profiles")
def get_profiles(authorization: Optional[str] = Header(default=None)):
    _require_permission(authorization, "profiles.view")
    profiles, assignments = ensure_profiles_state(_admin._STATE)
    desktop_policy = ensure_desktop_policy(_admin._STATE)
    catalog = ensure_themes_catalog(_admin._STATE)
    return {
        "profiles": list(profiles.values()),
        "assignments": assignments,
        "resolution_layers": RESOLUTION_LAYERS,
        "approved_themes": [t for t in catalog if t.get("kind", "desktop") == "desktop"],
        "approved_login_themes": [t for t in catalog if t.get("kind") == "login"],
        "themes_catalog": catalog,
        "approved_packages": APPROVED_PACKAGES,
        "known_apps": _compute_known_desktop_apps(profiles, _admin._STATE),
        "desktop_policy": desktop_policy,
        "audit_log": _admin._STATE.get("profile_audit_log", []),
        "location_independent": True,
    }


# ---------------------------------------------------------------------------
# Catalogue & Boutique de thèmes KDE / SDDM (KDE Store OCS)
# ---------------------------------------------------------------------------

_CURATED_STORE_THEMES: List[Dict[str, Any]] = [
    {"id": "Sweet", "name": "Sweet KDE", "kind": "desktop", "source": "KDE Store", "author": "EliverLara", "swatch": "#c026d3", "preview_url": "", "download_url": "https://store.kde.org/p/1294174"},
    {"id": "Nordic", "name": "Nordic KDE", "kind": "desktop", "source": "KDE Store", "author": "EliverLara", "swatch": "#5e81ac", "preview_url": "", "download_url": "https://store.kde.org/p/1327093"},
    {"id": "Graphite-kde", "name": "Graphite KDE", "kind": "desktop", "source": "KDE Store", "author": "vinceliuice", "swatch": "#334155", "preview_url": "", "download_url": "https://store.kde.org/p/1661959"},
    {"id": "Layan-kde", "name": "Layan KDE", "kind": "desktop", "source": "KDE Store", "author": "vinceliuice", "swatch": "#4f46e5", "preview_url": "", "download_url": "https://store.kde.org/p/1325246"},
    {"id": "McMojave-kde", "name": "McMojave KDE", "kind": "desktop", "source": "KDE Store", "author": "vinceliuice", "swatch": "#64748b", "preview_url": "", "download_url": "https://store.kde.org/p/1305025"},
    {"id": "Sugar-Candy-SDDM", "name": "Sugar Candy (SDDM)", "kind": "login", "source": "KDE Store", "author": "MarianArlt", "swatch": "#ec4899", "preview_url": "", "download_url": "https://store.kde.org/p/1312658"},
    {"id": "Corners-SDDM", "name": "Corners (SDDM)", "kind": "login", "source": "KDE Store", "author": "aczw", "swatch": "#0ea5e9", "preview_url": "", "download_url": "https://store.kde.org/p/1918432"},
]


class ThemeCreatePayload(BaseModel):
    id: str
    name: str
    kind: str = "desktop"  # desktop | login
    source: Optional[str] = "Manuel"
    author: Optional[str] = ""
    swatch: Optional[str] = "#0284c7"
    preview_url: Optional[str] = ""
    download_url: Optional[str] = ""
    allowed_for_users: Optional[bool] = True


class ThemeUpdatePayload(BaseModel):
    name: Optional[str] = None
    kind: Optional[str] = None
    swatch: Optional[str] = None
    preview_url: Optional[str] = None
    download_url: Optional[str] = None
    allowed_for_users: Optional[bool] = None


@router.get("/themes")
def list_themes_catalog(authorization: Optional[str] = Header(default=None)):
    _require_permission(authorization, "profiles.view")
    catalog = ensure_themes_catalog(_admin._STATE)
    return {
        "themes": catalog,
        "desktop_themes": [t for t in catalog if t.get("kind", "desktop") == "desktop"],
        "login_themes": [t for t in catalog if t.get("kind") == "login"],
    }


@router.get("/themes/store/search")
def search_kde_theme_store(
    q: str = "",
    kind: str = "all",
    authorization: Optional[str] = Header(default=None),
):
    """Recherche des thèmes KDE / SDDM sur KDE Store (api.kde-look.org) avec fallback curaté."""
    _require_permission(authorization, "profiles.view")
    query = (q or "").strip()
    kind_filter = (kind or "all").strip().lower()
    results: List[Dict[str, Any]] = []

    try:
        import requests as _req
        params: Dict[str, Any] = {"pagesize": 20, "format": "json"}
        if query:
            params["search"] = query
        if kind_filter == "login":
            params["categories"] = "101"
        elif kind_filter == "desktop":
            params["categories"] = "121"
        resp = _req.get("https://api.kde-look.org/ocs/v1/content/data", params=params, timeout=6)
        if resp.status_code == 200:
            items = resp.json().get("data") or []
            for item in items:
                if not isinstance(item, dict):
                    continue
                tname = str(item.get("name") or "").strip()
                if not tname:
                    continue
                typename = str(item.get("typename") or "").lower()
                detected_kind = "login" if "sddm" in typename or "login" in typename else "desktop"
                if kind_filter in ("desktop", "login") and detected_kind != kind_filter:
                    continue
                slug_id = re.sub(r"[^a-zA-Z0-9._-]+", "-", tname).strip("-") or f"kde-{item.get('id', 'theme')}"
                results.append({
                    "id": slug_id[:64],
                    "store_id": str(item.get("id") or ""),
                    "name": tname[:80],
                    "kind": detected_kind,
                    "typename": item.get("typename") or "KDE Theme",
                    "source": "KDE Store",
                    "author": str(item.get("personid") or "")[:64],
                    "preview_url": str(item.get("previewpic1") or "")[:512],
                    "download_url": str(item.get("downloadlink1") or "")[:1024],
                    "swatch": "#0ea5e9" if detected_kind == "desktop" else "#0369a1",
                })
    except Exception:
        pass

    if not results:
        q_low = query.lower()
        for item in _CURATED_STORE_THEMES:
            if kind_filter in ("desktop", "login") and item["kind"] != kind_filter:
                continue
            if q_low and q_low not in item["name"].lower() and q_low not in item["id"].lower():
                continue
            results.append(dict(item))

    return {"results": results, "source": "KDE Store"}


@router.post("/themes")
def add_theme_to_catalog(req: ThemeCreatePayload, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    clean_id = re.sub(r"[^a-zA-Z0-9._-]+", "-", (req.id or "").strip()).strip("-")
    if not clean_id or len(clean_id) > 64:
        raise HTTPException(status_code=400, detail="Identifiant de thème invalide.")
    kind = "login" if req.kind == "login" else "desktop"
    catalog = ensure_themes_catalog(_admin._STATE)
    if any(t.get("id") == clean_id for t in catalog):
        raise HTTPException(status_code=409, detail=f"Le thème '{clean_id}' existe déjà dans le catalogue.")

    entry = {
        "id": clean_id,
        "name": (req.name or clean_id).strip()[:80],
        "kind": kind,
        "source": (req.source or "Manuel").strip()[:40],
        "author": (req.author or "").strip()[:64],
        "swatch": (req.swatch or "#0284c7").strip()[:16],
        "preview_url": (req.preview_url or "").strip()[:512],
        "download_url": (req.download_url or "").strip()[:1024],
        "allowed_for_users": bool(req.allowed_for_users if req.allowed_for_users is not None else True),
        "builtin": False,
    }
    catalog.append(entry)
    record_profile_audit(_admin._STATE, actor=actor, action="add_theme", profile_id=clean_id, detail=f"Thème ajouté ({kind})")
    _save_state(_admin._STATE)
    return {"status": "created", "theme": entry}


@router.patch("/themes/{theme_id}")
def update_theme_in_catalog(
    theme_id: str,
    req: ThemeUpdatePayload,
    authorization: Optional[str] = Header(default=None),
):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    catalog = ensure_themes_catalog(_admin._STATE)
    target = next((t for t in catalog if t.get("id") == theme_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="Thème introuvable.")
    if req.name is not None and req.name.strip():
        target["name"] = req.name.strip()[:80]
    if req.kind in ("desktop", "login"):
        target["kind"] = req.kind
    if req.swatch is not None and req.swatch.strip():
        target["swatch"] = req.swatch.strip()[:16]
    if req.preview_url is not None:
        target["preview_url"] = req.preview_url.strip()[:512]
    if req.download_url is not None:
        target["download_url"] = req.download_url.strip()[:1024]
    if req.allowed_for_users is not None:
        target["allowed_for_users"] = bool(req.allowed_for_users)
    record_profile_audit(_admin._STATE, actor=actor, action="update_theme", profile_id=theme_id, detail="Thème modifié")
    _save_state(_admin._STATE)
    return {"status": "updated", "theme": target}


@router.delete("/themes/{theme_id}")
def delete_theme_from_catalog(theme_id: str, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    catalog = ensure_themes_catalog(_admin._STATE)
    target = next((t for t in catalog if t.get("id") == theme_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="Thème introuvable.")
    if target.get("builtin"):
        raise HTTPException(status_code=400, detail="Les thèmes intégrés ne peuvent pas être supprimés.")
    _admin._STATE["themes_catalog"] = [t for t in catalog if t.get("id") != theme_id]
    record_profile_audit(_admin._STATE, actor=actor, action="delete_theme", profile_id=theme_id, detail="Thème retiré du catalogue")
    _save_state(_admin._STATE)
    return {"status": "deleted", "id": theme_id}


class DesktopPolicyPayload(BaseModel):
    login_theme: Optional[str] = None
    login_theme_policy: Optional[str] = None
    desktop_theme: Optional[str] = None
    desktop_theme_policy: Optional[str] = None
    desktop_theme_mode: Optional[str] = None
    wallpaper: Optional[Dict[str, Any]] = None
    taskbar_position: Optional[str] = None
    welcome_app: Optional[Dict[str, Any]] = None
    lyux_apps: Optional[List[Dict[str, Any]]] = None
    taskbar_apps: Optional[List[str]] = None
    desktop_icons: Optional[List[str]] = None
    web_shortcuts: Optional[List[Dict[str, str]]] = None
    kiosk_restrictions: Optional[Dict[str, bool]] = None
    kde_access: Optional[Dict[str, Dict[str, bool]]] = None


_THEME_ID_RE = re.compile(r"^[a-zA-Z0-9._-]{1,64}$")
_APP_ID_RE = re.compile(r"^[a-zA-Z0-9._+-]{1,64}$")


@router.get("/profiles/desktop-policy")
def get_desktop_policy(authorization: Optional[str] = Header(default=None)):
    _require_permission(authorization, "profiles.view")
    policy = ensure_desktop_policy(_admin._STATE)
    return {
        "desktop_policy": policy,
        "approved_themes": APPROVED_THEMES,
        "approved_login_themes": DEFAULT_LOGIN_THEMES,
    }


@router.put("/profiles/desktop-policy")
def update_desktop_policy(req: DesktopPolicyPayload, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    policy = dict(ensure_desktop_policy(_admin._STATE))

    if req.login_theme is not None:
        lt = req.login_theme.strip()
        if not _THEME_ID_RE.match(lt):
            raise HTTPException(status_code=400, detail="Identifiant de thème de connexion invalide.")
        policy["login_theme"] = lt
    if req.login_theme_policy is not None:
        policy["login_theme_policy"] = "unlocked" if req.login_theme_policy == "unlocked" else "locked"
    if req.desktop_theme is not None:
        dt = req.desktop_theme.strip()
        if not _THEME_ID_RE.match(dt):
            raise HTTPException(status_code=400, detail="Identifiant de thème bureau invalide.")
        policy["desktop_theme"] = dt
    if req.desktop_theme_mode is not None:
        mode = "preset_list" if req.desktop_theme_mode == "preset_list" else "forced"
        policy["desktop_theme_mode"] = mode
        policy["desktop_theme_policy"] = "unlocked" if mode == "preset_list" else "locked"
    elif req.desktop_theme_policy is not None:
        unlocked = req.desktop_theme_policy == "unlocked"
        policy["desktop_theme_policy"] = "unlocked" if unlocked else "locked"
        policy["desktop_theme_mode"] = "preset_list" if unlocked else "forced"

    if req.wallpaper is not None and isinstance(req.wallpaper, dict):
        wp = dict(policy.get("wallpaper") or {})
        wp["preset"] = str(req.wallpaper.get("preset") or wp.get("preset") or "lyux-ocean").strip()[:64]
        wp["url"] = str(req.wallpaper.get("url") if req.wallpaper.get("url") is not None else wp.get("url", "")).strip()
        wp["locked"] = bool(req.wallpaper.get("locked", wp.get("locked", True)))
        policy["wallpaper"] = wp
        kiosk = dict(policy.get("kiosk_restrictions") or DEFAULT_KIOSK_RESTRICTIONS)
        kiosk["lock_wallpaper"] = wp["locked"]
        policy["kiosk_restrictions"] = kiosk

    if req.taskbar_position is not None and req.taskbar_position in ("bottom", "top", "left", "right"):
        policy["taskbar_position"] = req.taskbar_position

    if req.welcome_app is not None and isinstance(req.welcome_app, dict):
        mode = req.welcome_app.get("mode")
        wa_mode = mode if mode in ("disabled", "lyux", "custom") else "disabled"
        cleaned_custom = []
        for item in (req.welcome_app.get("custom_apps") or []):
            if not isinstance(item, dict):
                continue
            cid = re.sub(r"[^a-zA-Z0-9._-]+", "-", str(item.get("id") or "").strip()).strip("-")[:64]
            cname = str(item.get("name") or "").strip()[:80]
            if not cid or not cname:
                continue
            cleaned_custom.append({
                "id": cid,
                "name": cname,
                "filename": str(item.get("filename") or f"{cid}.py").strip()[:120],
                "code": str(item.get("code") or "")[:500_000],
            })
        active_cid = str(req.welcome_app.get("active_custom_id") or "").strip()
        if wa_mode == "custom" and not any(a["id"] == active_cid for a in cleaned_custom):
            active_cid = cleaned_custom[0]["id"] if cleaned_custom else ""
            if not active_cid:
                wa_mode = "disabled"
        policy["welcome_app"] = {
            "mode": wa_mode,
            "active_custom_id": active_cid,
            "custom_apps": cleaned_custom,
        }
        for app_entry in policy.get("lyux_apps") or []:
            if isinstance(app_entry, dict) and app_entry.get("id") == "welcome":
                app_entry["enabled"] = wa_mode != "disabled"

    if req.lyux_apps is not None:
        cleaned_apps = []
        for item in req.lyux_apps:
            if not isinstance(item, dict):
                continue
            aid = str(item.get("id") or "").strip()
            if not _APP_ID_RE.match(aid):
                continue
            cleaned_apps.append({
                "id": aid,
                "name": str(item.get("name") or aid).strip()[:80],
                "enabled": bool(item.get("enabled", False)),
                "replaceable": bool(item.get("replaceable", True)),
            })
        policy["lyux_apps"] = cleaned_apps

    if req.taskbar_apps is not None or req.desktop_icons is not None:
        profiles, _ = ensure_profiles_state(_admin._STATE)
        known_ids = {a["id"] for a in _compute_known_desktop_apps(profiles, _admin._STATE)}
        if req.taskbar_apps is not None:
            cleaned_tb = []
            for a in req.taskbar_apps:
                aid = (a or "").strip()
                if aid and _APP_ID_RE.match(aid) and aid in known_ids and aid not in cleaned_tb:
                    cleaned_tb.append(aid)
            policy["taskbar_apps"] = cleaned_tb
        if req.desktop_icons is not None:
            cleaned_di = []
            for a in req.desktop_icons:
                aid = (a or "").strip()
                if aid and _APP_ID_RE.match(aid) and aid in known_ids and aid not in cleaned_di:
                    cleaned_di.append(aid)
            policy["desktop_icons"] = cleaned_di

    if req.web_shortcuts is not None:
        cleaned_shortcuts = []
        for sc in req.web_shortcuts:
            if not isinstance(sc, dict):
                continue
            name = str(sc.get("name") or "").strip()[:64]
            url = str(sc.get("url") or "").strip()[:512]
            if not name or not (url.startswith("https://") or url.startswith("http://")):
                raise HTTPException(status_code=400, detail=f"Raccourci web invalide : {name or url}")
            cleaned_shortcuts.append({"name": name, "url": url})
        policy["web_shortcuts"] = cleaned_shortcuts

    if req.kiosk_restrictions is not None:
        kiosk = dict(policy.get("kiosk_restrictions") or DEFAULT_KIOSK_RESTRICTIONS)
        for k in DEFAULT_KIOSK_RESTRICTIONS:
            if k in req.kiosk_restrictions:
                kiosk[k] = bool(req.kiosk_restrictions[k])
        policy["kiosk_restrictions"] = kiosk

    if req.kde_access is not None:
        kde_acc = {k: dict(v) for k, v in (policy.get("kde_access") or DEFAULT_KDE_ACCESS).items()}
        for mod_id, defaults in DEFAULT_KDE_ACCESS.items():
            patch_mod = req.kde_access.get(mod_id)
            if isinstance(patch_mod, dict):
                kde_acc[mod_id] = {
                    role_k: bool(patch_mod.get(role_k, kde_acc.get(mod_id, defaults).get(role_k, False)))
                    for role_k in ("eleve", "enseignant", "viesco", "technicien")
                }
        policy["kde_access"] = kde_acc
        # Synchroniser les flags Kiosk principaux pour les postes élèves
        kiosk = dict(policy.get("kiosk_restrictions") or DEFAULT_KIOSK_RESTRICTIONS)
        kiosk["lock_users_kcm"] = not kde_acc["kcm_users"]["eleve"]
        kiosk["lock_network_kcm"] = not kde_acc["kcm_networkmanagement"]["eleve"]
        kiosk["lock_sddm_kcm"] = not kde_acc["kcm_sddm"]["eleve"]
        kiosk["lock_updates_kcm"] = not kde_acc["kcm_updates"]["eleve"]
        kiosk["lock_wallpaper"] = not kde_acc["kcm_wallpaper"]["eleve"]
        kiosk["lock_panels"] = not kde_acc["kcm_panels"]["eleve"]
        kiosk["disable_shell_access"] = not kde_acc["action_shell_access"]["eleve"]
        policy["kiosk_restrictions"] = kiosk

    policy["updated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    _admin._STATE["desktop_policy"] = policy
    record_profile_audit(_admin._STATE, actor=actor, action="update_desktop_policy", profile_id="desktop_policy", detail="Politique visuelle et KDE Kiosk mise à jour")
    _save_state(_admin._STATE)
    return {"status": "updated", "desktop_policy": policy}


@router.get("/profiles/welcome-app/default")
def get_default_welcome_app(authorization: Optional[str] = Header(default=None)):
    """Retourne le code source par défaut de l'application Python de bienvenue."""
    _require_permission(authorization, "profiles.view")
    from profiles import load_default_welcome_app_code
    return {"code": load_default_welcome_app_code(), "filename": "lyux-desktop/applications/welcome/src/main.py"}


@router.get("/client/desktop-policy")
def get_client_desktop_policy():
    """Politique visuelle, SDDM, bureau, thèmes et application de bienvenue destinée aux postes clients."""
    policy = dict(ensure_desktop_policy(_admin._STATE))
    catalog = ensure_themes_catalog(_admin._STATE)
    wa = policy.get("welcome_app") or {}
    wa_mode = wa.get("mode", "disabled")
    active_custom = None
    if wa_mode == "custom":
        cid = wa.get("active_custom_id")
        active_custom = next((a for a in (wa.get("custom_apps") or []) if a.get("id") == cid), None)
    policy["resolved_welcome_app"] = {
        "mode": wa_mode,
        "name": active_custom.get("name") if active_custom else ("Bienvenue LyuX" if wa_mode == "lyux" else ""),
        "filename": active_custom.get("filename") if active_custom else "main.py",
        "code": active_custom.get("code", "") if active_custom else "",
    }
    policy["themes_catalog"] = catalog
    return {"desktop_policy": policy}


@router.post("/profiles")
def upsert_profile(req: ProfileUpsertPayload, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    profiles, _ = ensure_profiles_state(_admin._STATE)
    pid = req.id.strip().lower()
    if not pid:
        raise HTTPException(status_code=400, detail="Identifiant de profil requis.")
    if req.desktop_theme not in APPROVED_THEME_IDS_BY_KIND["desktop"]:
        raise HTTPException(status_code=400, detail="Thème de bureau hors catalogue approuvé.")
    if req.login_theme not in APPROVED_THEME_IDS_BY_KIND["sddm"]:
        raise HTTPException(status_code=400, detail="Thème de connexion hors catalogue approuvé.")
    if req.lock_theme not in APPROVED_THEME_IDS_BY_KIND["lock"]:
        raise HTTPException(status_code=400, detail="Thème de verrouillage hors catalogue approuvé.")
    for pol_name, pol_val in (
        ("desktop_theme_policy", req.desktop_theme_policy),
        ("login_theme_policy", req.login_theme_policy),
        ("lock_policy", req.lock_policy),
    ):
        if pol_val not in ("locked", "choice"):
            raise HTTPException(status_code=400, detail=f"Politique invalide pour {pol_name}.")
    invalid_pkgs = [p for p in req.packages if p not in APPROVED_PACKAGES]
    if invalid_pkgs:
        raise HTTPException(status_code=400, detail=f"Paquets non approuvés : {', '.join(invalid_pkgs)}")

    profiles[pid] = {
        "id": pid,
        "name": req.name.strip() or pid,
        "description": req.description.strip(),
        "scope": req.scope,
        "kiosk_locked": req.kiosk_locked,
        "packages": list(dict.fromkeys(req.packages)),
        "desktop_theme": req.desktop_theme,
        "desktop_theme_policy": req.desktop_theme_policy,
        "login_theme": req.login_theme,
        "login_theme_policy": req.login_theme_policy,
        "lock_theme": req.lock_theme,
        "lock_policy": req.lock_policy,
        "desktop_defaults": dict(req.desktop_defaults or {}),
        "defaults_version": max(1, int(req.defaults_version or 1)),
    }
    record_profile_audit(
        _admin._STATE,
        actor,
        "save_profile",
        pid,
        f"Thème={req.desktop_theme}, {len(profiles[pid]['packages'])} paquet(s), kiosk={req.kiosk_locked}",
    )
    _save_state(_admin._STATE)
    return {"status": "saved", "profile": profiles[pid]}


@router.post("/profiles/preview")
def preview_profile(
    req: ProfilePreviewPayload,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    _require_permission(authorization, "profiles.view")
    main_mod = _get_main_module()
    users = crud.get_all_users(db)
    profiles, _ = ensure_profiles_state(_admin._STATE)
    base = profiles.get(req.profile_id, {})
    theme = req.desktop_theme or base.get("desktop_theme", "lyux-ocean")
    pkgs = req.packages if req.packages is not None else base.get("packages", [])
    kiosk = req.kiosk_locked if req.kiosk_locked is not None else base.get("kiosk_locked", False)

    if req.target_type == "global":
        affected_count = len(main_mod.INVENTORY_FLEET) + len(users)
        scope_label = "Tout le lycée (tous postes et utilisateurs)"
    elif req.target_type == "role":
        affected_count = sum(1 for user in users if req.target_id in (user.roles or [user.role]))
        scope_label = f"Rôle {req.target_id}"
    elif req.target_type == "group":
        affected_count = sum(1 for user in users if (user.classe or "").upper() == req.target_id.upper())
        scope_label = f"Classe / groupe {req.target_id}"
    elif req.target_type == "machine":
        affected_count = 1
        scope_label = f"Poste pilote {req.target_id}"
    else:
        affected_count = 1
        scope_label = f"Utilisateur {req.target_id}"

    return {
        "profile_id": req.profile_id,
        "scope_label": scope_label,
        "affected_count": affected_count,
        "desktop_theme": theme,
        "packages": pkgs,
        "kiosk_locked": kiosk,
        "pilot_recommended": req.target_type in ("global", "role"),
    }


@router.post("/profiles/pilot")
def pilot_profile(req: ProfilePilotPayload, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    if req.target_type not in ("machine", "group"):
        raise HTTPException(status_code=400, detail="Un pilote doit cibler un poste (machine) ou un groupe (group).")
    profiles, assignments = ensure_profiles_state(_admin._STATE)
    if req.profile_id not in profiles:
        raise HTTPException(status_code=404, detail="Profil introuvable.")
    entry = {
        "target_type": req.target_type,
        "target_id": req.target_id.strip(),
        "profile_id": req.profile_id,
    }
    assignments = [
        a for a in assignments
        if not (a.get("target_type") == entry["target_type"] and a.get("target_id") == entry["target_id"])
    ]
    assignments.append(entry)
    _admin._STATE["profile_assignments"] = assignments
    record_profile_audit(_admin._STATE, actor, "pilot_apply", req.profile_id, f"Pilote sur {req.target_type}:{entry['target_id']}")
    _save_state(_admin._STATE)
    return {"status": "pilot_applied", "assignment": entry}


@router.post("/profiles/{profile_id}/reset")
def reset_profile_to_default(profile_id: str, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    profiles, _ = ensure_profiles_state(_admin._STATE)
    pid = profile_id.strip().lower()
    if pid not in DEFAULT_PROFILES:
        raise HTTPException(status_code=404, detail="Aucun profil par défaut LyuX correspondant.")
    profiles[pid] = dict(DEFAULT_PROFILES[pid])
    record_profile_audit(_admin._STATE, actor, "reset_default", pid, "Restauration du profil LyuX par défaut")
    _save_state(_admin._STATE)
    return {"status": "reset", "profile": profiles[pid]}


@router.post("/profiles/assign")
def assign_profile(req: ProfileAssignPayload, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    if req.target_type not in ("global", "role", "group", "user", "machine"):
        raise HTTPException(status_code=400, detail="target_type invalide (global, role, group, user, machine uniquement).")
    profiles, assignments = ensure_profiles_state(_admin._STATE)
    if req.profile_id not in profiles:
        raise HTTPException(status_code=404, detail="Profil introuvable.")
    entry = {
        "target_type": req.target_type,
        "target_id": req.target_id.strip() or "*",
        "profile_id": req.profile_id,
    }
    assignments = [
        a for a in assignments
        if not (a.get("target_type") == entry["target_type"] and a.get("target_id") == entry["target_id"])
    ]
    assignments.append(entry)
    _admin._STATE["profile_assignments"] = assignments
    record_profile_audit(_admin._STATE, actor, "assign_profile", req.profile_id, f"Affecté à {req.target_type}:{entry['target_id']}")
    _save_state(_admin._STATE)
    return {"status": "assigned", "assignment": entry}


@router.post("/profiles/unassign")
def unassign_profile(req: ProfileAssignPayload, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    _, assignments = ensure_profiles_state(_admin._STATE)
    before = len(assignments)
    assignments = [
        a for a in assignments
        if not (
            a.get("target_type") == req.target_type
            and a.get("target_id") == req.target_id
            and a.get("profile_id") == req.profile_id
        )
    ]
    if len(assignments) == before:
        raise HTTPException(status_code=404, detail="Affectation introuvable.")
    _admin._STATE["profile_assignments"] = assignments
    record_profile_audit(_admin._STATE, actor, "unassign_profile", req.profile_id, f"Retiré de {req.target_type}:{req.target_id}")
    _save_state(_admin._STATE)
    return {"status": "unassigned"}


@router.delete("/profiles/{profile_id}")
def delete_profile(profile_id: str, authorization: Optional[str] = Header(default=None)):
    actor = _require_permission(authorization, "profiles.manage")["username"]
    pid = profile_id.strip().lower()
    if pid in DEFAULT_PROFILES:
        raise HTTPException(status_code=400, detail="Impossible de supprimer un profil système par défaut.")
    profiles, assignments = ensure_profiles_state(_admin._STATE)
    if pid not in profiles:
        raise HTTPException(status_code=404, detail="Profil introuvable.")
    profiles.pop(pid, None)
    _admin._STATE["profile_assignments"] = [a for a in assignments if a.get("profile_id") != pid]
    record_profile_audit(_admin._STATE, actor, "delete_profile", pid, "Profil personnalisé supprimé")
    _save_state(_admin._STATE)
    return {"status": "deleted", "profile_id": pid}


@router.get("/profiles/resolve")
def resolve_profile_endpoint(
    username: Optional[str] = None,
    role: Optional[str] = None,
    groups: Optional[str] = None,
    hostname: Optional[str] = None,
):
    group_list = [g.strip() for g in groups.split(",")] if groups else []
    return resolve_effective_profile(
        _admin._STATE,
        username=username,
        role=role,
        groups=group_list,
        hostname=hostname,
    )

