from typing import Any, Dict, Optional
from fastapi import APIRouter, Header, HTTPException

from . import admin as _admin
from .admin import ReleaseCreatePayload, ReleaseRevokePayload

router = APIRouter()

# ------------------------------------------------------------------------------
# Versions OS & Dépôt (ADR-019)
# ------------------------------------------------------------------------------

@router.get("/releases")
def get_releases():
    main_mod = _admin._get_main_module()
    reg_data = _admin._get_registry().list_releases()
    return {
        "server_version": main_mod.SYSTEM_SETTINGS.get("lyux_version", "1.0.0"),
        "releases": reg_data["releases"],
        "policy": reg_data["policy"],
        "public_keys": reg_data["public_keys"],
        "audit_log": reg_data["audit_log"],
    }


@router.post("/releases")
def create_release(req: ReleaseCreatePayload, authorization: Optional[str] = Header(default=None)):
    actor = _admin._require_admin(authorization)
    ok, res = _admin._get_registry().create_draft(
        version=req.version,
        profile_id=req.profile_id,
        channel=req.channel,
        family=req.family,
        notes=req.notes,
        artifacts=req.artifacts,
        actor=actor,
    )
    if not ok:
        raise HTTPException(status_code=400, detail=res)
    return {"status": "created", "release": res}


@router.post("/releases/{release_id}/sign")
def sign_release_endpoint(release_id: str, authorization: Optional[str] = Header(default=None)):
    actor = _admin._require_admin(authorization)
    ok, res = _admin._get_registry().sign_release(release_id, actor=actor)
    if not ok:
        raise HTTPException(status_code=400, detail=res)
    return {"status": "signed", "release": res}


@router.post("/releases/{release_id}/publish")
def publish_release_endpoint(release_id: str, authorization: Optional[str] = Header(default=None)):
    actor = _admin._require_admin(authorization)
    ok, res = _admin._get_registry().publish_release(release_id, actor=actor)
    if not ok:
        raise HTTPException(status_code=400, detail=res)
    return {"status": "published", "release": res}


@router.post("/releases/{release_id}/revoke")
def revoke_release_endpoint(
    release_id: str,
    req: Optional[ReleaseRevokePayload] = None,
    authorization: Optional[str] = Header(default=None),
):
    actor = _admin._require_admin(authorization)
    ok, res = _admin._get_registry().revoke_release(release_id, actor=actor, reason=(req.reason if req else ""))
    if not ok:
        raise HTTPException(status_code=400, detail=res)
    return {"status": "revoked", "release": res}


@router.post("/releases/{release_id}/rollback")
def rollback_release_endpoint(release_id: str, authorization: Optional[str] = Header(default=None)):
    actor = _admin._require_admin(authorization)
    ok, res = _admin._get_registry().rollback_to_release(release_id, actor=actor)
    if not ok:
        raise HTTPException(status_code=400, detail=res)
    return {"status": "published", "release": res}


@router.post("/releases/keys/rotate")
def rotate_release_keys(authorization: Optional[str] = Header(default=None)):
    actor = _admin._require_admin(authorization)
    reg = _admin._get_registry()
    bundle = reg.key_manager.rotate_key()
    reg._record_audit(actor, "rotate_key", bundle["active_key_id"], f"Rotation Ed25519 (secours={bundle.get('backup_key_id')})")
    reg._atomic_save()
    return {"status": "rotated", "public_keys": bundle}


@router.get("/releases/audit")
def get_release_audit():
    return {"audit_log": _admin._get_registry().list_releases()["audit_log"]}


@router.put("/releases/policy")
def update_release_policy(policy: Dict[str, Any]):
    updated = _admin._get_registry().update_policy(policy)
    return {"status": "updated", "policy": updated}

