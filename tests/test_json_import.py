import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text


API_ROOT = Path(__file__).resolve().parents[1] / "lyux-server-api"
IMPORT_SCRIPT = API_ROOT / "scripts" / "import_json_to_db.py"
ALEMBIC_INI = API_ROOT / "alembic.ini"
sys.path.insert(0, str(API_ROOT / "src"))
from security import verify_password  # noqa: E402


def _run(command: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=API_ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=True,
    )


def test_json_import_dry_run_backup_hashing_and_idempotence(tmp_path):
    data_dir = tmp_path / "database"
    source_dir = tmp_path / "legacy-json"
    data_dir.mkdir()
    source_dir.mkdir()

    (source_dir / "admin_state.json").write_text(
        json.dumps({
            "setup": {
                "configured": True,
                "school_name": "Test School",
                "domain": "test.lyux.lan",
                "network": {"server_ip": "10.20.30.1"},
                "modules": {"samba_ad": True},
                "default_profiles": ["standard"],
            },
            "roles": [{"id": "admin"}],
        }),
        encoding="utf-8",
    )
    (source_dir / "users_state.json").write_text(
        json.dumps([
            {
                "username": "migration.admin",
                "display_name": "Migration Admin",
                "role": "admin",
                "roles": ["admin", "technicien"],
                "password": "Synthetic-Only-Password",
                "classe": "Administration",
                "room": "ALL",
                "is_supreme": True,
            }
        ]),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["LYUX_DATA_DIR"] = str(data_dir)
    import importlib.util as _ilu
    if _ilu.find_spec("alembic") is not None:
        _run([sys.executable, "-m", "alembic", "-c", str(ALEMBIC_INI), "upgrade", "head"], env)
    else:
        from database import Base
        import orm_models  # noqa: F401
        tmp_engine = create_engine(f"sqlite:///{(data_dir / 'lyux.db').as_posix()}")
        Base.metadata.create_all(tmp_engine)
        tmp_engine.dispose()

    dry_run = _run([sys.executable, str(IMPORT_SCRIPT), "--source-dir", str(source_dir)], env)
    dry_report = json.loads(dry_run.stdout)
    assert dry_report["mode"] == "dry-run"
    assert dry_report["setup"] == "created"
    assert dry_report["users_created"] == 1
    assert dry_report["backup_dir"] is None

    engine = create_engine(f"sqlite:///{(data_dir / 'lyux.db').as_posix()}")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM users")).scalar_one() == 0
        assert connection.execute(text("SELECT COUNT(*) FROM setups")).scalar_one() == 0

    applied = _run([sys.executable, str(IMPORT_SCRIPT), "--source-dir", str(source_dir), "--apply"], env)
    applied_report = json.loads(applied.stdout)
    assert applied_report["mode"] == "apply"
    assert applied_report["setup"] == "created"
    assert applied_report["users_created"] == 1
    backup_dir = Path(applied_report["backup_dir"])
    assert (backup_dir / "admin_state.json").is_file()
    assert (backup_dir / "users_state.json").is_file()

    with engine.connect() as connection:
        user = connection.execute(
            text("SELECT username, roles, password_hash FROM users WHERE username = :username"),
            {"username": "migration.admin"},
        ).mappings().one()
        setup = connection.execute(text("SELECT school_name, server_ip FROM setups WHERE id = 1")).mappings().one()
    assert user["username"] == "migration.admin"
    assert verify_password("Synthetic-Only-Password", user["password_hash"])
    assert "Synthetic-Only-Password" not in user["password_hash"]
    assert setup["school_name"] == "Test School"
    assert setup["server_ip"] == "10.20.30.1"

    repeated = _run([sys.executable, str(IMPORT_SCRIPT), "--source-dir", str(source_dir), "--apply"], env)
    repeated_report = json.loads(repeated.stdout)
    assert repeated_report["setup"] == "already-present"
    assert repeated_report["users_created"] == 0
    assert repeated_report["users_skipped"] == 1
    with engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM users")).scalar_one() == 1
    engine.dispose()