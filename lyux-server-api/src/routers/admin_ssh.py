import datetime
import threading
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import admin as _admin
from .admin import (
    _require_permission,
    _save_state,
    crud,
    exec_ssh_batch,
    get_db,
    get_ssh_ca_public_key,
)

router = APIRouter()

# ---------------------------------------------------------------------------
# Administration SSH nominative (CA éphémère)
# ---------------------------------------------------------------------------

_SSH_LOCK = threading.Lock()


def is_machine_ssh_enabled(hostname: str) -> bool:
    key = (hostname or "").strip().upper()
    if not key:
        return False
    return bool(_admin._STATE.get("ssh_enabled_machines", {}).get(key, False))


def set_machine_ssh_enabled(hostname: str, enabled: bool) -> None:
    key = (hostname or "").strip().upper()
    if not key:
        return
    with _SSH_LOCK:
        mapping = _admin._STATE.setdefault("ssh_enabled_machines", {})
        mapping[key] = bool(enabled)
        _save_state(_admin._STATE)


class SshExecPayload(BaseModel):
    command: str
    room_id: Optional[str] = None
    hostnames: Optional[List[str]] = None
    timeout: Optional[int] = 15


@router.get("/client/ssh-ca")
def get_client_ssh_ca():
    """Retourne uniquement la clé publique de la CA SSH serveur (jamais la clé privée)."""
    try:
        pub_key = _admin.get_ssh_ca_public_key(_admin.DATA_DIR / "keys")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"CA SSH indisponible : {exc}") from exc
    return {"algorithm": "ssh-ed25519", "public_key": pub_key}


@router.post("/parc/ssh/exec")
def exec_parc_ssh(
    req: SshExecPayload,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    """Exécute une commande SSH sur une machine ou une salle avec le compte de l'admin connecté."""
    actor_view = _require_permission(authorization, "parc.ssh_exec")
    if not (actor_view.get("is_supreme") or actor_view.get("effective_role") == "admin"):
        raise HTTPException(
            status_code=403,
            detail="Seuls les comptes Administrateur ou Suprême peuvent exécuter des commandes SSH.",
        )

    command = (req.command or "").strip()
    if not command or "\x00" in command or len(command) > 1000:
        raise HTTPException(status_code=400, detail="Commande invalide ou trop longue (max 1000 caractères).")

    timeout = max(3, min(60, int(req.timeout or 15)))
    all_machines = crud.get_machines(db)

    wanted_hosts = {h.strip().upper() for h in (req.hostnames or []) if h and h.strip()}
    selected = []
    for m in all_machines:
        if wanted_hosts:
            if m.hostname.upper() in wanted_hosts:
                selected.append(m)
        elif req.room_id and m.room_id == req.room_id:
            selected.append(m)

    if not selected:
        raise HTTPException(status_code=404, detail="Aucun poste cible trouvé.")

    targets: List[Dict[str, str]] = []
    skipped_results: List[Dict[str, Any]] = []
    for m in selected:
        if not is_machine_ssh_enabled(m.hostname):
            skipped_results.append({
                "hostname": m.hostname,
                "ip": m.ip_address or "",
                "ok": False,
                "exit_code": -1,
                "stdout": "",
                "stderr": "Administration SSH non autorisée à l'enrôlement sur ce poste.",
                "duration_ms": 0,
            })
        elif not (m.ip_address or "").strip():
            skipped_results.append({
                "hostname": m.hostname,
                "ip": "",
                "ok": False,
                "exit_code": -1,
                "stdout": "",
                "stderr": "Adresse IP inconnue pour ce poste.",
                "duration_ms": 0,
            })
        else:
            targets.append({"hostname": m.hostname, "ip": m.ip_address.strip()})

    try:
        exec_results = _admin.exec_ssh_batch(
            _admin.DATA_DIR / "keys",
            targets,
            actor_view["username"],
            command,
            timeout=timeout,
        ) if targets else []
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erreur d'exécution SSH : {exc}") from exc

    all_results = exec_results + skipped_results

    audit_entry = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "actor": actor_view["username"],
        "is_supreme": bool(actor_view.get("is_supreme")),
        "effective_role": actor_view.get("effective_role"),
        "room_id": req.room_id or "",
        "targets": [m.hostname for m in selected],
        "command": command,
        "ok_count": sum(1 for r in all_results if r.get("ok")),
        "total_count": len(all_results),
    }
    with _SSH_LOCK:
        logs = _admin._STATE.setdefault("ssh_audit_log", [])
        logs.insert(0, audit_entry)
        _admin._STATE["ssh_audit_log"] = logs[:200]
        _save_state(_admin._STATE)

    return {
        "actor": actor_view["username"],
        "is_supreme": bool(actor_view.get("is_supreme")),
        "effective_role": actor_view.get("effective_role"),
        "command": command,
        "results": all_results,
    }


@router.get("/parc/ssh/audit")
def get_parc_ssh_audit(authorization: Optional[str] = Header(default=None)):
    """Retourne l'historique d'audit des commandes SSH exécutées."""
    _require_permission(authorization, "parc.ssh_exec")
    return {"logs": _admin._STATE.get("ssh_audit_log", [])}


