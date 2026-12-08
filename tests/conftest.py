import sys
import os
import tempfile
from pathlib import Path

_PYTEST_TMP_DIR = Path(tempfile.mkdtemp(prefix="lyux_server_pytest_"))
(_PYTEST_TMP_DIR / "data").mkdir(parents=True, exist_ok=True)
(_PYTEST_TMP_DIR / "keys").mkdir(parents=True, exist_ok=True)
os.environ.setdefault("LYUX_AUTH_SECRET", "pytest-ephemeral-auth-secret-minimum-32-chars")
os.environ.setdefault("LYUX_DATA_DIR", str(_PYTEST_TMP_DIR / "data"))
os.environ.setdefault("LYUX_KEYS_DIR", str(_PYTEST_TMP_DIR / "keys"))
os.environ.setdefault("LYUX_ADMIN_STATE", str(_PYTEST_TMP_DIR / "admin_state.json"))
os.environ.setdefault("LYUX_SYSTEM_SETTINGS_FILE", str(_PYTEST_TMP_DIR / "system_settings.json"))
os.environ.setdefault("LYUX_APPS_STATE_PATH", str(_PYTEST_TMP_DIR / "apps_state.json"))
os.environ.setdefault("LYUX_APT_REPO_DIR", str(_PYTEST_TMP_DIR / "apt-repo"))
os.environ.setdefault("LYUX_UPDATES_POLICY_FILE", str(_PYTEST_TMP_DIR / "updates_policy.json"))
import csv
import importlib.util
import xml.etree.ElementTree as ET
import pytest
import yaml
from fastapi.testclient import TestClient

def load_dynamic_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    spec.loader.exec_module(module)
    return module

def _resolve_path(rel_path: str) -> Path:
    return ROOT_DIR / rel_path

@pytest.fixture(scope="session")
def project_root() -> Path:
    return ROOT_DIR

@pytest.fixture(scope="session", autouse=True)
def _ensure_session_database():
    api_src = str(_resolve_path("lyux-server/lyux-server-api/src"))
    if api_src not in sys.path:
        sys.path.insert(0, api_src)
    import database
    import orm_models  # noqa: F401
    from security import hash_password
    database.Base.metadata.create_all(bind=database.engine)
    with database.SessionLocal() as db:
        if db.query(orm_models.User).filter(orm_models.User.username == "lyux-admin").first() is None:
            db.add(orm_models.User(
                username="lyux-admin",
                display_name="Administrateur LyuX",
                role="admin",
                roles=["admin"],
                classe="Administration",
                room="ALL",
                status="active",
                is_active=True,
                is_supreme=True,
                password_hash=hash_password("LyuxAdmin2026!"),
            ))
        for uname, dname, rname, cls in (
            ("lucas.martin", "Lucas Martin", "eleve", "1G1"),
            ("emma.bernard", "Emma Bernard", "eleve", "1G1"),
            ("thomas.durand", "Thomas Durand", "enseignant", "Profs_Maths"),
        ):
            if db.query(orm_models.User).filter(orm_models.User.username == uname).first() is None:
                db.add(orm_models.User(
                    username=uname,
                    display_name=dname,
                    role=rname,
                    roles=[rname],
                    classe=cls,
                    room="B204",
                    status="active",
                    is_active=True,
                    password_hash=hash_password("TempTest2026!"),
                ))
        for mhost, bid, rid, mac, ip, mrole, is_prof in (
            ("b204-pc01", "BAT-B", "B204", "08:00:27:00:01:01", "192.168.10.30", "eleve", False),
            ("b204-pc02", "BAT-B", "B204", "08:00:27:00:01:02", "192.168.10.31", "eleve", False),
            ("b204-prof", "BAT-B", "B204", "08:00:27:00:01:99", "192.168.10.39", "prof", True),
            ("s102-pc01", "BAT-B", "S102", "08:00:27:00:02:01", "192.168.10.40", "eleve", False),
            ("c14-pc01", "BAT-C", "C14", "08:00:27:00:03:01", "192.168.10.13", "eleve", False),
        ):
            if db.query(orm_models.Machine).filter(orm_models.Machine.hostname == mhost).first() is None:
                db.add(orm_models.Machine(
                    hostname=mhost,
                    building_id=bid,
                    room_id=rid,
                    mac_address=mac,
                    ip_address=ip,
                    role=mrole,
                    is_teacher_pc=is_prof,
                    status="online",
                ))
        db.commit()


@pytest.fixture(scope="session")
def server_api_module(_ensure_session_database):
    api_src = str(_resolve_path("lyux-server/lyux-server-api/src"))
    if api_src not in sys.path:
        sys.path.insert(0, api_src)
    import main
    return main

@pytest.fixture(scope="session")
def api_client(server_api_module):
    return TestClient(server_api_module.app)


@pytest.fixture(scope="session")
def auth_headers(server_api_module):
    import time
    import admin_routes
    tok = admin_routes._sign_token({"sub": "lyux-admin", "roles": ["admin"], "exp": int(time.time()) + 7200})
    return {"Authorization": f"Bearer {tok}"}

@pytest.fixture(scope="session")
def docker_compose_data() -> dict:
    dc_path = _resolve_path("lyux-server/lyux-server-infra/docker-compose.yml")
    assert dc_path.exists(), f"Fichier docker-compose introuvable : {dc_path}"
    with open(dc_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

@pytest.fixture(scope="session")
def ansible_inventory_data() -> dict:
    inv_path = _resolve_path("os-builder/lyux-ansible/inventory/hosts.yml")
    assert inv_path.exists(), f"Inventaire Ansible introuvable : {inv_path}"
    with open(inv_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

@pytest.fixture(scope="session")
def test_users_csv() -> list:
    csv_path = _resolve_path("lyux-server/lyux-server-infra/configs/utilisateurs-test.csv")
    assert csv_path.exists(), f"Fichier CSV utilisateurs introuvable : {csv_path}"
    users = []
    with open(csv_path, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            users.append(row)
    return users


ROOT_DIR = Path(__file__).resolve().parents[2]

def _dir(rel: str) -> Path:
    return ROOT_DIR / rel

SERVER_INFRA_DIR = _dir("lyux-server/lyux-server-infra")

ANSIBLE_DIR = _dir("os-builder/lyux-ansible")

ENROLLMENT_DIR = _dir("lyux-desktop/applications/enrollment")

LAB_VM_DIR = _dir("os-builder/lyux-lab-vm")

ISO_BUILDER_DIR = _dir("os-builder/lyux-iso-builder")

STATION_DIR = _dir("lyux-desktop/applications/station")

WELCOME_DIR = _dir("lyux-desktop/applications/welcome")

REPORT_DIR = _dir("lyux-desktop/applications/report")

SERVER_API_DIR = _dir("lyux-server/lyux-server-api")

EXPECTED_PORTS = {
    "admin_ui": {"port": 8087, "protocol": "tcp", "transport": "http", "scope": "all"},
    "api": {"port": 8000, "protocol": "tcp", "transport": "http", "scope": "all"},
    "lam": {"port": 8082, "protocol": "tcp", "transport": "http", "scope": "admin_staff"},
    "glpi": {"port": 8085, "protocol": "tcp", "transport": "http", "scope": "all"},
    "uptime_kuma": {"port": 3001, "protocol": "tcp", "transport": "http", "scope": "admin"},
    "ldap": {"port": 389, "protocol": "tcp", "transport": "ldap", "scope": "domain"},
    "ldaps": {"port": 636, "protocol": "tcp", "transport": "ldaps", "scope": "domain"},
    "kerberos": {"port": 88, "protocol": "tcp_udp", "transport": "krb5", "scope": "domain"},
    "cifs": {"port": 445, "protocol": "tcp", "transport": "smb", "scope": "domain"},
    "veyon_service": {"port": 11100, "protocol": "tcp", "transport": "veyon", "scope": "classroom"},
    "veyon_feature": {"port": 11200, "protocol": "tcp", "transport": "veyon", "scope": "classroom"},
    "veyon_demo": {"port": 11400, "protocol": "tcp", "transport": "veyon", "scope": "classroom"},
    "apt_cache": {"port": 3142, "protocol": "tcp", "transport": "http", "scope": "proxy"}
}

MANDATORY_USERS = [
    {"username": "lucas.martin", "nom": "martin", "prenom": "lucas", "role": "eleve", "classe": "1G1", "room": "B204"},
    {"username": "emma.bernard", "nom": "bernard", "prenom": "emma", "role": "eleve", "classe": "1G1", "room": "B204"},
    {"username": "hugo.dubois", "nom": "dubois", "prenom": "hugo", "role": "eleve", "classe": "1G2", "room": "S102"},
    {"username": "lea.thomas", "nom": "thomas", "prenom": "lea", "role": "eleve", "classe": "1G2", "room": "S102"},
    {"username": "thomas.durand", "nom": "durand", "prenom": "thomas", "role": "enseignant", "classe": "Profs_Maths", "room": "B204"},
    {"username": "sophie.leroy", "nom": "leroy", "prenom": "sophie", "role": "enseignant", "classe": "Profs_Sciences", "room": "S102"},
    {"username": "claire.viesco", "nom": "viesco", "prenom": "claire", "role": "viesco", "classe": "VieScolaire", "room": "VIESCO"},
    {"username": "alain.direction", "nom": "direction", "prenom": "alain", "role": "administration", "classe": "Direction", "room": "ADMIN"}
]

@pytest.fixture(scope="session")
def mandatory_users():
    return MANDATORY_USERS

@pytest.fixture(scope="session")
def expected_ports():
    return EXPECTED_PORTS

@pytest.fixture(scope="session")
def pam_mount_xml_path():
    p = ANSIBLE_DIR / "roles" / "lyux-base" / "templates" / "pam_mount.conf.xml.j2"
    assert p.exists(), f"Fichier pam_mount introuvable : {p}"
    return p

@pytest.fixture(scope="session")
def sssd_conf_path():
    p = ANSIBLE_DIR / "roles" / "lyux-base" / "templates" / "sssd.conf.j2"
    assert p.exists(), f"Fichier sssd.conf introuvable : {p}"
    return p

@pytest.fixture(scope="session")
def smb_conf_path():
    p = SERVER_INFRA_DIR / "configs" / "samba" / "smb.conf.template"
    assert p.exists(), f"Fichier smb.conf.template introuvable : {p}"
    return p

@pytest.fixture(scope="session")
def preseed_iso_path():
    p = ISO_BUILDER_DIR / "preseed" / "preseed.cfg"
    assert p.exists(), f"Fichier preseed.cfg introuvable : {p}"
    return p

@pytest.fixture(scope="session")
def preseed_vbox_path():
    p = LAB_VM_DIR / "configs" / "vbox-preseed-kde-fr.cfg"
    assert p.exists(), f"Fichier vbox preseed introuvable : {p}"
    return p

@pytest.fixture(scope="session")
def paths():
    return {
        "root": ROOT_DIR,
        "docs": ROOT_DIR / ".github" / "docs",
        "tests_dir": ROOT_DIR / "lyux-server" / "tests",
        "server_infra": SERVER_INFRA_DIR,
        "ansible": ANSIBLE_DIR,
        "enrollment": ENROLLMENT_DIR,
        "lab_vm": LAB_VM_DIR,
        "iso_builder": ISO_BUILDER_DIR,
        "station": STATION_DIR,
        "welcome": WELCOME_DIR,
        "report": REPORT_DIR,
        "server_api": SERVER_API_DIR
    }
