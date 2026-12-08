import json
import logging
import os
from pathlib import Path
from typing import Any, Dict

logger = logging.getLogger("lyux.settings")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SETTINGS_FILE = Path(os.environ.get("LYUX_SYSTEM_SETTINGS_FILE", str(DATA_DIR / "system_settings.json")))

DEFAULTS: Dict[str, Any] = {
    "enrollment_enabled": True,
    "lyux_version": "1.0.0",
    "lyux_build": "20261122",
    "github_repo": "FlowCreativeStudio/OperationManchot",
    "github_branch": "main",
    "last_update_check": "2026-11-22T13:00:00Z",
    "update_available": False,
    "latest_version": "1.0.0",
    "auto_update_clients": True,
    "apt_cache_enabled": True,
    "nas_sync_enabled": True,
    "nas_share_path": "/srv/samba/homes",
    "desktop_profile_enabled": True,
    "desktop_defaults_version": 1,
}


def load_settings(settings_file: Path = SETTINGS_FILE) -> Dict[str, Any]:
    if settings_file.exists():
        try:
            merged = dict(DEFAULTS)
            merged.update(json.loads(settings_file.read_text(encoding="utf-8")))
            return merged
        except Exception as exc:
            logger.warning("Échec lecture system_settings (%s) : %s", settings_file, exc)
    return dict(DEFAULTS)


def save_settings(state: Dict[str, Any], settings_file: Path = SETTINGS_FILE) -> None:
    try:
        settings_file.parent.mkdir(parents=True, exist_ok=True)
        settings_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as exc:
        logger.warning("Échec écriture system_settings (%s) : %s", settings_file, exc)
