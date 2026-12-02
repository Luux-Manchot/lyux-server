#!/usr/bin/env python3
"""One-shot, non-destructive import of legacy API JSON state into SQLite."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

API_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_ROOT / "src"))

import crud  # noqa: E402
from database import DATA_DIR, SessionLocal, configure_database, engine  # noqa: E402
from orm_models import Setup  # noqa: E402
from security import hash_password  # noqa: E402
from sqlalchemy import inspect  # noqa: E402


def _read_json(path: Path, expected_type: type) -> Any:
    if not path.exists():
        return [] if expected_type is list else {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Impossible de lire {path.name}: {exc}") from exc
    if not isinstance(value, expected_type):
        raise ValueError(f"Format JSON inattendu dans {path.name}.")
    return value


def _setup_values(state: dict[str, Any]) -> dict[str, Any] | None:
    raw = state.get("setup")
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("La propriété setup de admin_state.json doit être un objet.")
    network = raw.get("network") or {}
    return {
        "configured": bool(raw.get("configured", False)),
        "school_name": str(raw.get("school_name") or ""),
        "uai_code": str(raw.get("uai_code") or ""),
        "academy": str(raw.get("academy") or ""),
        "school_year": str(raw.get("school_year") or ""),
        "domain": str(raw.get("domain") or "lyux.lan"),
        "admin_email": str(raw.get("admin_email") or ""),
        "server_ip": str(raw.get("server_ip") or network.get("server_ip") or ""),
        "timezone": str(raw.get("timezone") or "Europe/Paris"),
        "network": network if isinstance(network, dict) else {},
        "modules": raw.get("modules") if isinstance(raw.get("modules"), dict) else {},
        "enrollment_enabled": bool(raw.get("enrollment_enabled", True)),
        "auto_update": bool(raw.get("auto_update", True)),
        "update_window": str(raw.get("update_window") or ""),
        "default_profiles": raw.get("default_profiles") if isinstance(raw.get("default_profiles"), list) else [],
    }


def _user_values(raw: dict[str, Any]) -> dict[str, Any]:
    username = str(raw.get("username") or "").strip().lower()
    if not username:
        raise ValueError("Un utilisateur importé ne possède pas de username.")

    roles = raw.get("roles")
    if not isinstance(roles, list) or not roles:
        roles = [str(raw.get("role") or "eleve")]
    roles = [str(role) for role in roles if str(role).strip()]
    role = str(raw.get("role") or (roles[0] if roles else "eleve"))

    password_hash = raw.get("password_hash")
    if password_hash:
        if not isinstance(password_hash, str) or not password_hash.startswith("pbkdf2_sha256$"):
            raise ValueError(f"Hash non reconnu pour {username}; import annulé pour éviter un compte inutilisable.")
    else:
        legacy_password = raw.get("password")
        password_hash = hash_password(str(legacy_password)) if legacy_password else None

    status = str(raw.get("status") or "active")
    return {
        "username": username,
        "display_name": str(raw.get("display_name") or username),
        "email": str(raw.get("email") or ""),
        "role": role,
        "roles": roles or [role],
        "password_hash": password_hash,
        "classe": str(raw.get("classe") or ""),
        "subgroup": str(raw.get("subgroup") or ""),
        "groups": raw.get("groups") if isinstance(raw.get("groups"), list) else [],
        "room": str(raw.get("room") or ""),
        "status": status,
        "is_supreme": bool(raw.get("is_supreme", False)),
        "is_active": bool(raw.get("is_active", status != "disabled")),
    }


def _backup_sources(source_dir: Path, backup_root: Path) -> Path | None:
    sources = [source_dir / "admin_state.json", source_dir / "users_state.json"]
    existing = [path for path in sources if path.is_file()]
    if not existing:
        return None
    stamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S%f%z")
    backup_dir = backup_root / f"json-import-{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=False)
    for path in existing:
        shutil.copy2(path, backup_dir / path.name)
    return backup_dir


def import_json_state(source_dir: Path, *, apply: bool, backup_root: Path | None = None) -> dict[str, Any]:
    admin_state = _read_json(source_dir / "admin_state.json", dict)
    users = _read_json(source_dir / "users_state.json", list)
    if any(not isinstance(user, dict) for user in users):
        raise ValueError("Chaque entrée de users_state.json doit être un objet.")

    setup_values = _setup_values(admin_state)
    user_values = [_user_values(user) for user in users]
    if not inspect(engine).has_table("users"):
        raise RuntimeError("Schéma SQLite absent; exécuter alembic upgrade head avant l’import.")

    backup_dir = None
    if apply:
        backup_dir = _backup_sources(source_dir, backup_root or source_dir / "migration-backups")

    result: dict[str, Any] = {
        "mode": "apply" if apply else "dry-run",
        "setup": "absent",
        "users_created": 0,
        "users_skipped": 0,
        "duplicate_usernames_skipped": 0,
        "backup_dir": str(backup_dir) if backup_dir else None,
    }
    seen: set[str] = set()

    with SessionLocal() as db:
        try:
            current_setup = crud.get_setup(db)
            if setup_values is not None:
                if current_setup is None:
                    result["setup"] = "created"
                    if apply:
                        crud.upsert_setup(db, setup_values)
                else:
                    result["setup"] = "already-present"

            for values in user_values:
                username = values["username"]
                if username in seen:
                    result["duplicate_usernames_skipped"] += 1
                    continue
                seen.add(username)
                if crud.get_user(db, username) is not None:
                    result["users_skipped"] += 1
                    continue
                result["users_created"] += 1
                if apply:
                    crud.create_user(db, values)
            if apply:
                db.commit()
            else:
                db.rollback()
        except Exception:
            db.rollback()
            raise

    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=DATA_DIR,
        help="Dossier contenant admin_state.json et users_state.json (défaut: LYUX_DATA_DIR).",
    )
    parser.add_argument(
        "--backup-dir",
        type=Path,
        default=None,
        help="Dossier de sauvegarde; par défaut <source-dir>/migration-backups.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Applique l’import. Sans cette option, effectue uniquement un dry-run transactionnel.",
    )
    args = parser.parse_args()

    configure_database()
    try:
        report = import_json_state(args.source_dir, apply=args.apply, backup_root=args.backup_dir)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())