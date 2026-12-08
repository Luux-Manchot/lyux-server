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
from state import (
    APT_REPOSITORY, APPS_CATALOG, BUILDINGS_CATALOG, CLASSES_CATALOG,
    CLIENT_PROFILE_REPORTS, CLIENT_STORAGE_REPORTS, CLIENT_VERSIONS,
    INVENTORY_FLEET, RECENT_TICKETS, RELEASE_REGISTRY, ROOM_CATALOG,
    SYSTEM_SETTINGS, is_fresh_install, machine_record_to_dict,
)
from routers import apps, auth, classes, client, control, parc, reports, rollover, sessions, settings as settings_router, users
from routers.admin import router as admin_router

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
    "/api/v1/auth/logout",
    "/api/v1/bootstrap/supreme-admin",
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


@app.get("/health")
def health_check():
    return {"status": "ok", "project": "LyuX Control API", "version": settings.VERSION, "api_version": "1"}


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

for _r in (
    admin_router,
    auth.router,
    users.router,
    classes.router,
    rollover.router,
    settings_router.router,
    parc.router,
    control.router,
    apps.router,
    client.router,
    sessions.router,
    reports.router,
):
    app.include_router(_r)

