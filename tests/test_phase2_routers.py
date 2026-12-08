import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_SRC = ROOT / "lyux-server-api" / "src"
ADMIN_UI_CLIENT = ROOT / "apps" / "admin-ui" / "src" / "api" / "client.js"
COCKPIT_DIR = ROOT / "apps" / "cockpit"


def test_main_py_under_300_lines():
    lines = (API_SRC / "main.py").read_text(encoding="utf-8").splitlines()
    assert len(lines) < 300, f"main.py trop long ({len(lines)} lignes)"


def test_system_settings_defined_once():
    defs = []
    for path in API_SRC.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "SYSTEM_SETTINGS":
                        defs.append(f"{path.name}:{node.lineno}")
    assert len(defs) == 1, f"SYSTEM_SETTINGS doit être défini 1 fois, trouvé : {defs}"


def test_wol_contract_and_admin_ui_routes(api_client):
    routes = {getattr(r, "path", "") for r in api_client.app.routes}
    assert "/api/v1/parc/status" in routes
    assert "/api/v1/control/wake" in routes
    assert not COCKPIT_DIR.exists(), "apps/cockpit doit être supprimé"

    client_js = ADMIN_UI_CLIENT.read_text(encoding="utf-8")
    for expected in (
        "/api/v1/control/wake",
        "/api/v1/parc/status",
        "/api/v1/parc/enrollment-toggle",
        "/api/v1/rollover/simulate",
        "/api/v1/rollover/apply",
        "/api/v1/students/change-class",
        "/api/v1/classes/assign-teacher",
        "/api/v1/classes/subgroups",
        "/health",
    ):
        assert expected in client_js, f"{expected} manquant dans admin-ui/src/api/client.js"
