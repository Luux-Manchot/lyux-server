import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
API_SRC = REPO_ROOT / "lyux-server-api" / "src"
if str(API_SRC) not in sys.path:
    sys.path.insert(0, str(API_SRC))

os.environ.setdefault("LYUX_AUTH_SECRET", "test-secret-for-unit-tests-only-32chars-min")

import pytest
from fastapi.testclient import TestClient


def test_p2_21_otp_bounds_and_entropy():
    from models import MachineEnrollmentRequest, OtpGenerationRequest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        OtpGenerationRequest(admin_user="admin", room_id="B204", validity_minutes=0)
    with pytest.raises(ValidationError):
        OtpGenerationRequest(admin_user="admin", room_id="B204", validity_minutes=999)
    with pytest.raises(ValidationError):
        MachineEnrollmentRequest(otp_code="123", room_id="B204", mac_address="AA:BB:CC:DD:EE:FF")


def test_p2_22_username_validation_blocks_traversal_and_newlines():
    from sessions import validate_system_username

    assert validate_system_username("Alice.Prof-01") == "alice.prof-01"
    for bad in ("../etc", "user\nroot:x:0:0::/:/bin/sh", "a/b", "a:b", "-rf", "a\x00b", ""):
        with pytest.raises(ValueError):
            validate_system_username(bad)


def test_p2_23_no_predictable_pass_format_in_main():
    src = (API_SRC / "main.py").read_text(encoding="utf-8")
    assert "strftime('%M%S')" not in src
    assert 'f"Pass{random.randint' not in src


def test_p2_24_samba_dns_updates_secure_only():
    smb = (REPO_ROOT / "lyux-server-infra" / "configs" / "samba" / "smb.conf.ad-dc").read_text(encoding="utf-8")
    assert "allow dns updates = secure only" in smb
    assert "nonsecure and secure" not in smb


def test_p2_25_backup_script_uses_umask_mktemp_and_no_cli_password():
    sh = (REPO_ROOT / "lyux-server-infra" / "scripts" / "backup-321.sh").read_text(encoding="utf-8")
    assert "umask 077" in sh
    assert "mktemp" in sh
    assert "trap cleanup EXIT" in sh
    assert "--defaults-extra-file" in sh
    assert '-p"${GLPI_DB_ROOT_PASSWORD' not in sh
    assert "BACKUP_ENCRYPTION_KEY" in sh
    assert "--symmetric --cipher-algo AES256" in sh
    assert 'rm -f "$TARGET_FILE"' in sh


def test_p2_26_token_revocation_on_logout():
    import admin_routes
    import main as main_mod

    client = TestClient(main_mod.app)
    token = admin_routes._sign_token({
        "sub": "admin",
        "jti": "jti-test-revoke-1",
        "iat": 9999999999,
        "exp": 9999999999,
    })
    assert admin_routes._verify_token(token) is not None
    res = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    assert admin_routes._verify_token(token) is None


def test_p2_27_rate_limiter_blocks_after_threshold():
    from fastapi import HTTPException
    from admin_routes import _RateLimiter

    limiter = _RateLimiter(max_attempts=3, window_seconds=60, lock_seconds=60)
    for _ in range(3):
        limiter.check_allowed("10.0.0.5", "alice")
        limiter.record_failure("10.0.0.5", "alice")
    with pytest.raises(HTTPException) as exc:
        limiter.check_allowed("10.0.0.5", "alice")
    assert exc.value.status_code == 429


def test_p2_28_host_header_injection_rejected():
    import main as main_mod

    client = TestClient(main_mod.app)
    res_bad = client.get("/", headers={"Host": 'evil.tld"><script>alert(1)</script>'})
    assert res_bad.status_code == 400

    res_ok = client.get("/", headers={"Host": "api.lyux.lan"})
    assert res_ok.status_code == 200
    assert "Content-Security-Policy" in res_ok.headers


def test_p2_29_url_allowlist_rejects_prefix_bypass_and_userinfo():
    from profile_trust import is_approved_artifact_url

    assert is_approved_artifact_url("https://deb.debian.org/debian/pool/pkg.deb") is True
    assert is_approved_artifact_url("http://lyux-server/pkg.deb") is True
    assert is_approved_artifact_url("http://lyux-server.attacker.tld/pkg.deb") is False
    assert is_approved_artifact_url("https://deb.debian.org@attacker.tld/pkg.deb") is False
    assert is_approved_artifact_url("http://deb.debian.org/pkg.deb") is False


def test_p3_30_cors_no_wildcard_with_credentials():
    src = (API_SRC / "main.py").read_text(encoding="utf-8")
    assert 'allow_origins=["*"]' not in src
    assert "allow_credentials=False" in src


def test_p3_31_lam_config_has_no_commented_master_password():
    lam_cfg = (REPO_ROOT / "lyux-server-infra" / "configs" / "lam" / "config.cfg").read_text(encoding="utf-8")
    assert "SSHA" not in lam_cfg
    assert "@@LAM_MASTER_PASSWORD_HASH@@" in lam_cfg

    setup_lam = (REPO_ROOT / "lyux-server-infra" / "scripts" / "setup-lam.sh").read_text(encoding="utf-8")
    assert "@@LAM_MASTER_PASSWORD_HASH@@" in setup_lam
    assert "{SSHA}" in setup_lam
    assert "trap cleanup_lam EXIT" in setup_lam


def test_p3_32_admin_ui_login_has_no_autofill_and_no_stale_dist():
    login_jsx = (REPO_ROOT / "apps" / "admin-ui" / "src" / "pages" / "Login" / "index.jsx").read_text(encoding="utf-8")
    assert "useState('')" in login_jsx
    assert not (REPO_ROOT / "apps" / "admin-ui" / "dist").exists()


def test_p3_33_no_hardcoded_lab_passwords_in_infra_scripts_or_csv():
    sh = (REPO_ROOT / "lyux-server-infra" / "scripts" / "set-passwords.sh").read_text(encoding="utf-8")
    assert "Lyux2026!" not in sh
    assert "openssl rand" in sh

    csv_import = (REPO_ROOT / "lyux-server-infra" / "scripts" / "import-users-csv.py").read_text(encoding="utf-8")
    assert "LyuX@2026!" not in csv_import
    assert "secrets.token_urlsafe" in csv_import

    csv_txt = (REPO_ROOT / "lyux-server-infra" / "configs" / "utilisateurs-test.csv").read_text(encoding="utf-8")
    cockpit_html = (REPO_ROOT / "apps" / "cockpit" / "lyux" / "index.html").read_text(encoding="utf-8")
    users_state = (REPO_ROOT / "lyux-server-api" / "data" / "users_state.json").read_text(encoding="utf-8")
    main_py = (API_SRC / "main.py").read_text(encoding="utf-8")

    forbidden_pwds = (
        "LyuX@2026!",
        "LyuX2026!",
        "Prof@2026!",
        "VieSco@2026!",
        "Direct@2026!",
        "LyuxRoot2026!",
        "LyuxAdmin2026!",
        "LyuxDeploy2026!",
        "Eleve2026!",
        "Prof2026!",
        "Viesco2026!",
        "Admin2026!",
    )
    for pw in forbidden_pwds:
        assert pw not in csv_txt
        assert pw not in cockpit_html
        assert pw not in users_state
        assert pw not in main_py
