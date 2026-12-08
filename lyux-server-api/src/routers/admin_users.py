from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import admin as _admin
from .admin import (
    APPROVED_THEMES,
    APPROVED_THEME_IDS_BY_KIND,
    User,
    UserUpdatePayload,
    _require_admin,
    _require_auth,
    _require_permission,
    _save_state,
    _user_to_dict,
    build_user_rbac_view,
    crud,
    ensure_rbac_state,
    get_db,
    hash_password,
    normalize_role_id,
    normalize_user_roles,
    resolve_effective_profile,
    revoke_user_tokens,
)
from .admin_profiles import UserPreferencesPayload

router = APIRouter()

@router.get("/users/{username}/preferences")
def get_user_preferences(username: str):
    key = username.strip().lower()
    prefs = _admin._STATE.get("user_preferences", {}).get(key, {})
    return {
        "username": key,
        "preferences": prefs,
        "approved_themes": [t for t in APPROVED_THEMES if t.get("kind") == "desktop"],
    }


@router.put("/users/{username}/preferences")
def set_user_preferences(username: str, req: UserPreferencesPayload):
    key = username.strip().lower()
    resolved = resolve_effective_profile(_admin._STATE, username=key)
    if resolved.get("desktop_theme_policy", "choice") == "locked":
        raise HTTPException(status_code=403, detail="Le thème est imposé par l'administration.")
    if req.desktop_theme and req.desktop_theme not in APPROVED_THEME_IDS_BY_KIND["desktop"]:
        raise HTTPException(status_code=400, detail="Thème hors catalogue approuvé.")
    _admin._STATE.setdefault("user_preferences", {}).setdefault(key, {})
    if req.desktop_theme:
        _admin._STATE["user_preferences"][key]["desktop_theme"] = req.desktop_theme
    _save_state(_admin._STATE)
    return {"success": True, "preferences": _admin._STATE["user_preferences"][key]}


@router.put("/users/{username}")
def update_user(
    username: str,
    req: UserUpdatePayload,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    actor = _require_permission(authorization, "users.manage")["username"]
    roles_catalog, matrix = ensure_rbac_state(_admin._STATE)
    valid_ids = {r["id"] for r in roles_catalog}
    target = username.strip().lower()
    user = crud.get_user(db, target)
    if user is None:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")

    if user.is_supreme:
        if req.status is not None and req.status != "active":
            raise HTTPException(status_code=403, detail="L'administrateur suprême ne peut pas être désactivé.")
        if req.roles is not None:
            requested = normalize_user_roles(req.roles, None, valid_ids)
            if requested != ["admin"]:
                raise HTTPException(status_code=403, detail="Le rôle de l'administrateur suprême ne peut pas être modifié.")
        elif req.role is not None and normalize_role_id(req.role) != "admin":
            raise HTTPException(status_code=403, detail="Le rôle de l'administrateur suprême ne peut pas être modifié.")
        if actor.lower() != target:
            raise HTTPException(status_code=403, detail="Seul l'administrateur suprême peut modifier son propre profil.")

    values: Dict[str, Any] = {}
    if req.display_name is not None:
        values["display_name"] = req.display_name.strip()
    if req.roles is not None:
        values["roles"] = normalize_user_roles(req.roles, None, valid_ids)
    elif req.role is not None:
        values["roles"] = normalize_user_roles([req.role], None, valid_ids)
    if "roles" in values:
        updated_view = build_user_rbac_view({**_user_to_dict(user), **values}, roles_catalog, matrix)
        values["role"] = updated_view["effective_role"]
    if req.classe is not None:
        values["classe"] = req.classe.strip()
    if req.groups is not None:
        values["groups"] = req.groups
    if req.status is not None:
        values["status"] = req.status
        values["is_active"] = req.status == "active"

    updated = crud.update_user(db, target, values)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    if "roles" in values or "role" in values or "status" in values:
        revoke_user_tokens(target)
    return {"status": "updated", "user": build_user_rbac_view(_user_to_dict(updated), roles_catalog, matrix)}


@router.delete("/users/{username}")
def delete_user(
    username: str,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    actor = _require_permission(authorization, "users.manage")["username"]
    target = username.strip().lower()
    user = crud.get_user(db, target)
    if user is None:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")
    if user.is_supreme:
        raise HTTPException(
            status_code=403,
            detail="Le compte administrateur suprême est protégé et ne peut pas être supprimé.",
        )
    if target == actor.lower():
        raise HTTPException(status_code=400, detail="Impossible de supprimer votre propre compte actif.")
    roles_catalog, matrix = ensure_rbac_state(_admin._STATE)
    view = build_user_rbac_view(_user_to_dict(user), roles_catalog, matrix)
    users = crud.get_all_users(db)
    admin_count = sum(
        1 for existing in users
        if build_user_rbac_view(_user_to_dict(existing), roles_catalog, matrix)["effective_role"] == "admin"
    )
    if view["effective_role"] == "admin" and admin_count <= 1:
        raise HTTPException(status_code=400, detail="Impossible de supprimer le dernier administrateur.")
    try:
        crud.delete_user(db, target)
        db.commit()
        revoke_user_tokens(target)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Impossible de supprimer ce compte car il est lié à des tickets.")
    except Exception:
        db.rollback()
        raise
    return {"status": "deleted", "username": target}

