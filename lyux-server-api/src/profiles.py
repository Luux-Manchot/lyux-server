"""
Modèle de profils globaux LyuX (indépendants des bâtiments et salles).

Un profil est affecté globalement au niveau du lycée :
- socle global (tous les postes / tous les utilisateurs),
- paramètres établissement,
- rôle effectif de l'utilisateur,
- classe / groupe pédagogique,
- surcharge utilisateur,
- surcharge matériel explicite (poste spécifique).

Aucune distinction implicite de bâtiment ou de salle n'entre dans la résolution
du profil utilisateur, garantissant la mobilité dans tout le lycée.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

RESOLUTION_LAYERS: List[str] = [
    "global",
    "school",
    "role",
    "group",
    "user",
    "machine",
]

APPROVED_THEMES: List[Dict[str, str]] = [
    {"id": "lyux-ocean", "kind": "desktop", "name": "LyuX Océan (Défaut)"},
    {"id": "lyux-dark", "kind": "desktop", "name": "LyuX Sombre"},
    {"id": "lyux-light", "kind": "desktop", "name": "LyuX Clair"},
    {"id": "bigsur-like", "kind": "desktop", "name": "Style Big Sur"},
    {"id": "com.github.vinceliuice.Orchis", "kind": "desktop", "name": "Orchis KDE (Clair)"},
    {"id": "com.github.vinceliuice.Orchis-dark", "kind": "desktop", "name": "Orchis KDE (Sombre)"},
    {"id": "com.github.vinceliuice.WhiteSur", "kind": "desktop", "name": "WhiteSur (Style macOS Clair)"},
    {"id": "com.github.vinceliuice.WhiteSur-dark", "kind": "desktop", "name": "WhiteSur (Style macOS Sombre)"},
    {"id": "org.kde.breeze.desktop", "kind": "desktop", "name": "KDE Breeze"},
    {"id": "lyux-sddm", "kind": "sddm", "name": "SDDM LyuX"},
    {"id": "breeze", "kind": "sddm", "name": "KDE Breeze (SDDM)"},
    {"id": "elarun", "kind": "sddm", "name": "Elarun (SDDM)"},
    {"id": "lyux-lock-default", "kind": "lock", "name": "Verrouillage LyuX"},
]

APPROVED_THEME_IDS = {t["id"] for t in APPROVED_THEMES}
APPROVED_THEME_IDS_BY_KIND: Dict[str, set] = {
    "sddm": {t["id"] for t in APPROVED_THEMES if t["kind"] == "sddm"},
    "lock": {t["id"] for t in APPROVED_THEMES if t["kind"] == "lock"},
    "desktop": {t["id"] for t in APPROVED_THEMES if t["kind"] == "desktop"},
}

APPROVED_PACKAGES: List[str] = [
    "firefox-esr",
    "libreoffice",
    "vlc",
    "thonny",
    "code",
    "git",
    "python3-pytest",
    "geogebra",
    "veyon",
    "obs-studio",
    "stellarium",
    "avogadro",
    "gimp",
    "inkscape",
    "audacity",
    "kdenlive",
    "wireshark",
    "nmap",
    "htop",
    "arduino",
]

DEFAULT_PROFILES: Dict[str, Dict[str, Any]] = {
    "global-socle": {
        "id": "global-socle",
        "name": "Socle global lycée",
        "description": "Configuration commune appliquée à tous les utilisateurs et postes du lycée",
        "scope": "global",
        "kiosk_locked": False,
        "packages": ["firefox-esr", "libreoffice", "vlc"],
        "desktop_theme": "lyux-ocean",
        "desktop_theme_policy": "choice",
        "login_theme": "lyux-sddm",
        "login_theme_policy": "locked",
        "lock_theme": "lyux-lock-default",
        "lock_policy": "locked",
        "desktop_defaults": {
            "taskbar_position": "bottom",
            "taskbar_apps": ["firefox-esr", "dolphin", "konsole"],
            "desktop_icons": ["firefox-esr", "trash"],
            "web_shortcuts": [],
        },
        "defaults_version": 1,
    },
    "eleve": {
        "id": "eleve",
        "name": "Profil Élève",
        "description": "Environnement élève standard avec restrictions Kiosk",
        "scope": "role",
        "kiosk_locked": True,
        "packages": ["thonny", "geogebra"],
        "desktop_theme": "lyux-ocean",
        "desktop_theme_policy": "choice",
        "login_theme": "lyux-sddm",
        "login_theme_policy": "locked",
        "lock_theme": "lyux-lock-default",
        "lock_policy": "locked",
        "desktop_defaults": {
            "taskbar_position": "bottom",
            "taskbar_apps": ["firefox-esr", "dolphin", "konsole"],
            "desktop_icons": ["mon-ent", "firefox-esr", "trash"],
            "web_shortcuts": [{"name": "Mon ENT", "url": "https://monlycee.net"}],
        },
        "defaults_version": 1,
    },
    "enseignant": {
        "id": "enseignant",
        "name": "Profil Professeur",
        "description": "Environnement pédagogique mobile avec Veyon Master et outils de classe",
        "scope": "role",
        "kiosk_locked": False,
        "packages": ["veyon", "libreoffice", "obs-studio"],
        "desktop_theme": "lyux-ocean",
    },
    "technicien": {
        "id": "technicien",
        "name": "Profil Technicien",
        "description": "Outils de diagnostic réseau, maintenance parc et console",
        "scope": "role",
        "kiosk_locked": False,
        "packages": ["wireshark", "nmap", "htop"],
        "desktop_theme": "lyux-dark",
    },
    "nsi": {
        "id": "nsi",
        "name": "Spécialité NSI",
        "description": "Environnement développement Python, C/C++, Web et Git",
        "scope": "group",
        "kiosk_locked": False,
        "packages": ["thonny", "code", "git", "python3-pytest"],
        "desktop_theme": "lyux-ocean",
    },
    "sciences": {
        "id": "sciences",
        "name": "Sciences & Labo",
        "description": "Outils de physique-chimie, SVT et acquisition",
        "scope": "group",
        "kiosk_locked": False,
        "packages": ["stellarium", "avogadro"],
        "desktop_theme": "lyux-ocean",
    },
    "multimedia": {
        "id": "multimedia",
        "name": "Arts & Multimédia",
        "description": "Création graphique, audio et montage vidéo",
        "scope": "group",
        "kiosk_locked": False,
        "packages": ["gimp", "inkscape", "audacity", "kdenlive"],
        "desktop_theme": "lyux-ocean",
    },
}

DEFAULT_PROFILE_ASSIGNMENTS: List[Dict[str, str]] = [
    {"target_type": "global", "target_id": "*", "profile_id": "global-socle"},
    {"target_type": "role", "target_id": "eleve", "profile_id": "eleve"},
    {"target_type": "role", "target_id": "enseignant", "profile_id": "enseignant"},
    {"target_type": "role", "target_id": "technicien", "profile_id": "technicien"},
    {"target_type": "group", "target_id": "T-NSI", "profile_id": "nsi"},
    {"target_type": "group", "target_id": "1-NSI", "profile_id": "nsi"},
]


def ensure_profiles_state(state: Dict[str, Any]) -> Tuple[Dict[str, Dict[str, Any]], List[Dict[str, str]]]:
    profiles = state.get("profiles")
    if not isinstance(profiles, dict) or not profiles:
        profiles = {k: dict(v) for k, v in DEFAULT_PROFILES.items()}
    else:
        for pid, pdata in DEFAULT_PROFILES.items():
            profiles.setdefault(pid, dict(pdata))
    state["profiles"] = profiles

    assignments = state.get("profile_assignments")
    if not isinstance(assignments, list) or not assignments:
        assignments = [dict(a) for a in DEFAULT_PROFILE_ASSIGNMENTS]
    state["profile_assignments"] = assignments

    audit = state.get("profile_audit_log")
    if not isinstance(audit, list):
        state["profile_audit_log"] = []
    return profiles, assignments


def record_profile_audit(
    state: Dict[str, Any],
    actor: str,
    action: str,
    profile_id: str,
    detail: str,
) -> Dict[str, Any]:
    import datetime

    ensure_profiles_state(state)
    entry = {
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "actor": actor,
        "action": action,
        "profile_id": profile_id,
        "detail": detail,
    }
    state["profile_audit_log"].insert(0, entry)
    state["profile_audit_log"] = state["profile_audit_log"][:50]
    return entry


def resolve_effective_profile(
    state: Dict[str, Any],
    username: Optional[str] = None,
    role: Optional[str] = None,
    groups: Optional[List[str]] = None,
    hostname: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Résout le profil effectif en empilant les couches dans l'ordre :
    global -> school -> role -> group -> user -> machine.
    Les bâtiments et salles physiques sont volontairement ignorés.
    """
    profiles, assignments = ensure_profiles_state(state)
    school_setup = state.get("setup", {})
    school_default_profiles = school_setup.get("default_profiles") or []

    matched_ids: List[str] = []
    layers_trace: List[Dict[str, str]] = []

    def _add(layer: str, pid: str) -> None:
        if pid in profiles:
            if pid not in matched_ids:
                matched_ids.append(pid)
            layers_trace.append({"layer": layer, "profile_id": pid})

    # 1. Global
    for a in assignments:
        if a.get("target_type") == "global":
            _add("global", a["profile_id"])
    if not matched_ids and "global-socle" in profiles:
        _add("global", "global-socle")

    # 2. School
    for pid in school_default_profiles:
        if pid in profiles and pid == "standard":
            _add("school", pid)

    # 3. Role
    norm_role = (role or "").strip().lower()
    if norm_role:
        for a in assignments:
            if a.get("target_type") == "role" and a.get("target_id", "").lower() == norm_role:
                _add("role", a["profile_id"])

    # 4. Group / Classe
    norm_groups = {g.strip().upper() for g in (groups or []) if g and g.strip()}
    for a in assignments:
        if a.get("target_type") == "group" and a.get("target_id", "").upper() in norm_groups:
            _add("group", a["profile_id"])

    # 5. User
    norm_user = (username or "").strip().lower()
    if norm_user:
        for a in assignments:
            if a.get("target_type") == "user" and a.get("target_id", "").lower() == norm_user:
                _add("user", a["profile_id"])

    # 6. Machine (matériel spécifique uniquement, jamais de salle)
    norm_host = (hostname or "").strip().upper()
    if norm_host:
        for a in assignments:
            if a.get("target_type") == "machine" and a.get("target_id", "").upper() == norm_host:
                _add("machine", a["profile_id"])

    merged_packages: List[str] = []
    kiosk_locked = False
    desktop_theme = "lyux-ocean"
    desktop_theme_policy = "choice"
    login_theme = "lyux-sddm"
    login_theme_policy = "locked"
    lock_theme = "lyux-lock-default"
    lock_policy = "locked"
    desktop_defaults: Dict[str, Any] = {}
    defaults_version = 1
    primary_profile = matched_ids[-1] if matched_ids else "global-socle"

    for pid in matched_ids:
        prof = profiles[pid]
        for pkg in prof.get("packages", []):
            if pkg not in merged_packages:
                merged_packages.append(pkg)
        if "kiosk_locked" in prof:
            kiosk_locked = bool(prof["kiosk_locked"])
        if prof.get("desktop_theme"):
            desktop_theme = prof["desktop_theme"]
        if prof.get("desktop_theme_policy") in ("locked", "choice"):
            desktop_theme_policy = prof["desktop_theme_policy"]
        if prof.get("login_theme"):
            login_theme = prof["login_theme"]
        if prof.get("login_theme_policy") in ("locked", "choice"):
            login_theme_policy = prof["login_theme_policy"]
        if prof.get("lock_theme"):
            lock_theme = prof["lock_theme"]
        if prof.get("lock_policy") in ("locked", "choice"):
            lock_policy = prof["lock_policy"]
        if prof.get("defaults_version") is not None:
            defaults_version = max(defaults_version, int(prof.get("defaults_version", 1)))
        for k, v in (prof.get("desktop_defaults") or {}).items():
            desktop_defaults[k] = v

    if norm_user and desktop_theme_policy != "locked" and not kiosk_locked:
        user_pref_theme = (state.get("user_preferences", {}).get(norm_user, {}) or {}).get("desktop_theme")
        if user_pref_theme and user_pref_theme in APPROVED_THEME_IDS_BY_KIND["desktop"]:
            desktop_theme = user_pref_theme

    return {
        "primary_profile": primary_profile,
        "applied_profiles": matched_ids,
        "layers": layers_trace,
        "packages": merged_packages,
        "kiosk_locked": kiosk_locked,
        "desktop_theme": desktop_theme,
        "desktop_theme_policy": desktop_theme_policy,
        "login_theme": login_theme,
        "login_theme_policy": login_theme_policy,
        "lock_theme": lock_theme,
        "lock_policy": lock_policy,
        "desktop_defaults": desktop_defaults,
        "defaults_version": defaults_version,
        "location_independent": True,
    }


DEFAULT_LOGIN_THEMES: List[Dict[str, str]] = [
    {"id": "lyux-sddm", "name": "LyuX SDDM (Défaut)"},
    {"id": "breeze", "name": "KDE Breeze"},
    {"id": "elarun", "name": "Elarun"},
]

DEFAULT_THEMES_CATALOG: List[Dict[str, Any]] = [
    {"id": "lyux-ocean", "name": "LyuX Océan (Défaut)", "kind": "desktop", "source": "Intégré", "swatch": "#0284c7", "allowed_for_users": True, "builtin": True},
    {"id": "lyux-dark", "name": "LyuX Sombre", "kind": "desktop", "source": "Intégré", "swatch": "#0f172a", "allowed_for_users": True, "builtin": True},
    {"id": "lyux-light", "name": "LyuX Clair", "kind": "desktop", "source": "Intégré", "swatch": "#e2e8f0", "allowed_for_users": True, "builtin": True},
    {"id": "com.github.vinceliuice.Orchis", "name": "Orchis KDE (Clair)", "kind": "desktop", "source": "Intégré ISO", "swatch": "#3b82f6", "allowed_for_users": True, "builtin": True},
    {"id": "com.github.vinceliuice.Orchis-dark", "name": "Orchis KDE (Sombre)", "kind": "desktop", "source": "Intégré ISO", "swatch": "#1e293b", "allowed_for_users": True, "builtin": True},
    {"id": "com.github.vinceliuice.WhiteSur", "name": "WhiteSur (Style macOS Clair)", "kind": "desktop", "source": "Intégré ISO", "swatch": "#f8fafc", "allowed_for_users": True, "builtin": True},
    {"id": "com.github.vinceliuice.WhiteSur-dark", "name": "WhiteSur (Style macOS Sombre)", "kind": "desktop", "source": "Intégré ISO", "swatch": "#111827", "allowed_for_users": True, "builtin": True},
    {"id": "org.kde.breeze.desktop", "name": "KDE Breeze", "kind": "desktop", "source": "Intégré", "swatch": "#1d99f3", "allowed_for_users": True, "builtin": True},
    {"id": "lyux-sddm", "name": "LyuX SDDM (Défaut)", "kind": "login", "source": "Intégré", "swatch": "#0369a1", "allowed_for_users": True, "builtin": True},
    {"id": "breeze", "name": "KDE Breeze (SDDM)", "kind": "login", "source": "Intégré", "swatch": "#1d99f3", "allowed_for_users": True, "builtin": True},
    {"id": "elarun", "name": "Elarun (SDDM)", "kind": "login", "source": "Intégré", "swatch": "#334155", "allowed_for_users": True, "builtin": True},
]


def ensure_themes_catalog(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Garantit la présence du catalogue de thèmes (bureau + connexion) dans l'état."""
    raw = state.get("themes_catalog")
    if not isinstance(raw, list) or not raw:
        state["themes_catalog"] = [dict(t) for t in DEFAULT_THEMES_CATALOG]
        return state["themes_catalog"]
    existing_ids = {t.get("id") for t in raw if isinstance(t, dict) and t.get("id")}
    for base in DEFAULT_THEMES_CATALOG:
        if base["id"] not in existing_ids:
            raw.append(dict(base))
    return raw

DEFAULT_KIOSK_RESTRICTIONS: Dict[str, bool] = {
    "lock_users_kcm": True,
    "lock_network_kcm": True,
    "lock_sddm_kcm": True,
    "lock_updates_kcm": False,
    "lock_wallpaper": True,
    "lock_panels": True,
    "disable_shell_access": False,
}

DEFAULT_KDE_ACCESS: Dict[str, Dict[str, bool]] = {
    "kcm_lookandfeel": {"eleve": False, "enseignant": True, "viesco": True, "technicien": True},
    "kcm_colors": {"eleve": False, "enseignant": True, "viesco": True, "technicien": True},
    "kcm_wallpaper": {"eleve": False, "enseignant": True, "viesco": True, "technicien": True},
    "kcm_panels": {"eleve": False, "enseignant": True, "viesco": False, "technicien": True},
    "kcm_screenlocker": {"eleve": False, "enseignant": True, "viesco": True, "technicien": True},
    "kcm_kwallet": {"eleve": True, "enseignant": True, "viesco": True, "technicien": True},
    "kcm_networkmanagement": {"eleve": False, "enseignant": False, "viesco": False, "technicien": True},
    "kcm_bluetooth": {"eleve": False, "enseignant": True, "viesco": False, "technicien": True},
    "kcm_users": {"eleve": False, "enseignant": False, "viesco": False, "technicien": True},
    "kcm_sddm": {"eleve": False, "enseignant": False, "viesco": False, "technicien": True},
    "kcm_updates": {"eleve": False, "enseignant": False, "viesco": False, "technicien": True},
    "kcm_powerdevil": {"eleve": False, "enseignant": True, "viesco": True, "technicien": True},
    "kcm_clock": {"eleve": False, "enseignant": False, "viesco": False, "technicien": True},
    "kcm_kscreen": {"eleve": True, "enseignant": True, "viesco": True, "technicien": True},
    "kcm_pulseaudio": {"eleve": True, "enseignant": True, "viesco": True, "technicien": True},
    "kcm_printer_manager": {"eleve": True, "enseignant": True, "viesco": True, "technicien": True},
    "kcm_keyboard_mouse": {"eleve": True, "enseignant": True, "viesco": True, "technicien": True},
    "action_shell_access": {"eleve": False, "enseignant": True, "viesco": False, "technicien": True},
    "action_discover": {"eleve": False, "enseignant": False, "viesco": False, "technicien": True},
}

def load_default_welcome_app_code() -> str:
    """Charge le code source réel de l'application Python de bienvenue (lyux-desktop/applications/welcome/src/main.py)."""
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "lyux-desktop" / "applications" / "welcome" / "src" / "main.py"
        if candidate.is_file():
            try:
                return candidate.read_text(encoding="utf-8")
            except Exception:
                pass
    return "# Fichier welcome/src/main.py introuvable sur le serveur.\n"


DEFAULT_WELCOME_SCRIPT = load_default_welcome_app_code()

DEFAULT_DESKTOP_POLICY: Dict[str, Any] = {
    "login_theme": "lyux-sddm",
    "login_theme_policy": "locked",
    "desktop_theme": "lyux-ocean",
    "desktop_theme_policy": "locked",
    "desktop_theme_mode": "forced",
    "wallpaper": {
        "preset": "lyux-ocean",
        "url": "",
        "locked": True,
    },
    "taskbar_position": "bottom",
    "welcome_app": {
        "mode": "disabled",
        "active_custom_id": "",
        "custom_apps": [],
    },
    "lyux_apps": [
        {"id": "welcome", "name": "Bienvenue LyuX", "enabled": False, "replaceable": True},
        {"id": "support", "name": "Support technique", "enabled": True, "replaceable": True},
    ],
    "taskbar_apps": [],
    "desktop_icons": [],
    "web_shortcuts": [],
    "kiosk_restrictions": dict(DEFAULT_KIOSK_RESTRICTIONS),
    "kde_access": {k: dict(v) for k, v in DEFAULT_KDE_ACCESS.items()},
    "updated_at": None,
}


def ensure_desktop_policy(state: Dict[str, Any]) -> Dict[str, Any]:
    """Garantit la présence d'une politique visuelle/bureau complète dans l'état."""
    raw = state.get("desktop_policy")
    if not isinstance(raw, dict):
        raw = {}
    raw_kde_access = raw.get("kde_access") if isinstance(raw.get("kde_access"), dict) else {}
    merged_kde_access = {
        k: {**v, **(raw_kde_access.get(k) if isinstance(raw_kde_access.get(k), dict) else {})}
        for k, v in DEFAULT_KDE_ACCESS.items()
    }
    raw_wp = raw.get("wallpaper") if isinstance(raw.get("wallpaper"), dict) else {}
    raw_wa = raw.get("welcome_app") if isinstance(raw.get("welcome_app"), dict) else {}
    raw_mode = raw_wa.get("mode")
    wa_mode = raw_mode if raw_mode in ("disabled", "lyux", "custom") else "disabled"
    custom_apps: List[Dict[str, str]] = []
    for entry in (raw_wa.get("custom_apps") if isinstance(raw_wa.get("custom_apps"), list) else []):
        if not isinstance(entry, dict):
            continue
        cid = str(entry.get("id") or "").strip()[:64]
        cname = str(entry.get("name") or "").strip()[:80]
        if not cid or not cname:
            continue
        custom_apps.append({
            "id": cid,
            "name": cname,
            "filename": str(entry.get("filename") or f"{cid}.py").strip()[:120],
            "code": str(entry.get("code") or ""),
        })
    active_cid = str(raw_wa.get("active_custom_id") or "").strip()
    if wa_mode == "custom" and not any(a["id"] == active_cid for a in custom_apps):
        active_cid = custom_apps[0]["id"] if custom_apps else ""
        if not active_cid:
            wa_mode = "disabled"

    theme_mode = "preset_list" if raw.get("desktop_theme_mode") == "preset_list" or raw.get("desktop_theme_policy") == "unlocked" else "forced"
    taskbar_pos = raw.get("taskbar_position") if raw.get("taskbar_position") in ("bottom", "top", "left", "right") else "bottom"
    merged = {
        "login_theme": str(raw.get("login_theme") or DEFAULT_DESKTOP_POLICY["login_theme"]).strip(),
        "login_theme_policy": "unlocked" if raw.get("login_theme_policy") == "unlocked" else "locked",
        "desktop_theme": str(raw.get("desktop_theme") or DEFAULT_DESKTOP_POLICY["desktop_theme"]).strip(),
        "desktop_theme_policy": "unlocked" if theme_mode == "preset_list" else "locked",
        "desktop_theme_mode": theme_mode,
        "wallpaper": {
            "preset": str(raw_wp.get("preset") or "lyux-ocean").strip(),
            "url": str(raw_wp.get("url") or "").strip(),
            "locked": bool(raw_wp.get("locked", True)),
        },
        "taskbar_position": taskbar_pos,
        "welcome_app": {
            "mode": wa_mode,
            "active_custom_id": active_cid,
            "custom_apps": custom_apps,
        },
        "lyux_apps": raw.get("lyux_apps") if isinstance(raw.get("lyux_apps"), list) else list(DEFAULT_DESKTOP_POLICY["lyux_apps"]),
        "taskbar_apps": raw.get("taskbar_apps") if isinstance(raw.get("taskbar_apps"), list) else list(DEFAULT_DESKTOP_POLICY["taskbar_apps"]),
        "desktop_icons": raw.get("desktop_icons") if isinstance(raw.get("desktop_icons"), list) else list(DEFAULT_DESKTOP_POLICY["desktop_icons"]),
        "web_shortcuts": raw.get("web_shortcuts") if isinstance(raw.get("web_shortcuts"), list) else list(DEFAULT_DESKTOP_POLICY["web_shortcuts"]),
        "kiosk_restrictions": {
            **DEFAULT_KIOSK_RESTRICTIONS,
            **(raw.get("kiosk_restrictions") if isinstance(raw.get("kiosk_restrictions"), dict) else {}),
        },
        "kde_access": merged_kde_access,
        "updated_at": raw.get("updated_at"),
    }
    state["desktop_policy"] = merged
    return merged
