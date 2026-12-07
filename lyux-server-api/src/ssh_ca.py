"""Autorité de certification SSH (CA) éphémère pour l'administration du parc LyuX.

- Stocke une paire Ed25519 CA dans DATA_DIR/keys/lyux_ssh_ca(.pub).
- Signe des certificats SSH à durée de vie très courte (60s par défaut) pour le
  compte nominatif exact de l'administrateur connecté (supreme / admin).
- Exécute des commandes à distance en parallèle sur une ou plusieurs machines.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_USERNAME_RE = re.compile(r"^[a-z_][a-z0-9._-]{0,31}$")
_IP_RE = re.compile(r"^[0-9a-fA-F:.]+$")

CA_KEY_NAME = "lyux_ssh_ca"
KNOWN_HOSTS_PATH = Path(os.getenv("LYUX_SSH_KNOWN_HOSTS", "/tmp/lyux_ssh_known_hosts"))


def _ca_paths(keys_dir: Path) -> Tuple[Path, Path]:
    priv = keys_dir / CA_KEY_NAME
    pub = keys_dir / f"{CA_KEY_NAME}.pub"
    return priv, pub


def ensure_ssh_ca(keys_dir: Path) -> Tuple[Path, Path]:
    """Crée la paire de clés CA SSH Ed25519 si elle n'existe pas encore."""
    keys_dir.mkdir(parents=True, exist_ok=True)
    priv, pub = _ca_paths(keys_dir)
    if priv.exists() and pub.exists():
        try:
            os.chmod(priv, 0o600)
        except OSError:
            pass
        return priv, pub

    if not shutil.which("ssh-keygen"):
        raise RuntimeError("ssh-keygen est introuvable sur le serveur.")

    if priv.exists():
        priv.unlink()
    if pub.exists():
        pub.unlink()

    res = subprocess.run(
        ["ssh-keygen", "-t", "ed25519", "-N", "", "-C", "lyux-ssh-ca", "-f", str(priv)],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if res.returncode != 0 or not priv.exists() or not pub.exists():
        raise RuntimeError(f"Échec génération CA SSH : {res.stderr.strip() or res.stdout.strip()}")
    try:
        os.chmod(priv, 0o600)
        os.chmod(pub, 0o644)
    except OSError:
        pass
    return priv, pub


def get_ssh_ca_public_key(keys_dir: Path) -> str:
    """Retourne la clé publique CA SSH au format OpenSSH."""
    _, pub = ensure_ssh_ca(keys_dir)
    return pub.read_text(encoding="utf-8").strip()


def issue_ephemeral_cert(
    keys_dir: Path,
    username: str,
    ttl_seconds: int = 60,
    work_dir: Optional[Path] = None,
) -> Tuple[Path, Path]:
    """Génère une paire éphémère et la signe avec la CA SSH pour `username`."""
    uname = (username or "").strip().lower()
    if not _USERNAME_RE.match(uname):
        raise ValueError(f"Nom d'utilisateur SSH invalide : {username!r}")
    if ttl_seconds < 10 or ttl_seconds > 300:
        raise ValueError("La durée de validité du certificat doit être comprise entre 10 et 300s.")

    ca_priv, _ = ensure_ssh_ca(keys_dir)
    if not shutil.which("ssh-keygen"):
        raise RuntimeError("ssh-keygen est introuvable sur le serveur.")

    target_dir = work_dir or Path(tempfile.mkdtemp(prefix="lyux-ssh-"))
    os.chmod(target_dir, 0o700)
    eph_priv = target_dir / "id_ed25519"
    eph_pub = target_dir / "id_ed25519.pub"
    eph_cert = target_dir / "id_ed25519-cert.pub"

    gen = subprocess.run(
        ["ssh-keygen", "-t", "ed25519", "-N", "", "-f", str(eph_priv)],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if gen.returncode != 0 or not eph_priv.exists():
        raise RuntimeError(f"Échec génération clé éphémère : {gen.stderr.strip()}")
    os.chmod(eph_priv, 0o600)

    key_id = f"lyux-{uname}-{int(time.time())}"
    sign = subprocess.run(
        [
            "ssh-keygen",
            "-s",
            str(ca_priv),
            "-I",
            key_id,
            "-n",
            uname,
            "-V",
            f"+{ttl_seconds}s",
            str(eph_pub),
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if sign.returncode != 0 or not eph_cert.exists():
        raise RuntimeError(f"Échec signature certificat SSH : {sign.stderr.strip()}")
    os.chmod(eph_cert, 0o644)
    return eph_priv, eph_cert


def exec_ssh_on_host(
    hostname: str,
    ip: str,
    username: str,
    command: str,
    key_path: Path,
    timeout: int = 15,
) -> Dict[str, Any]:
    """Exécute une commande sur un poste client via SSH avec clé/certificat éphémère."""
    start = time.monotonic()
    clean_ip = (ip or "").strip()
    if not clean_ip or not _IP_RE.match(clean_ip):
        return {
            "hostname": hostname,
            "ip": clean_ip,
            "ok": False,
            "exit_code": -1,
            "stdout": "",
            "stderr": "Adresse IP absente ou invalide.",
            "duration_ms": 0,
        }

    if not shutil.which("ssh"):
        return {
            "hostname": hostname,
            "ip": clean_ip,
            "ok": False,
            "exit_code": -1,
            "stdout": "",
            "stderr": "Client ssh introuvable sur le serveur.",
            "duration_ms": 0,
        }

    cmd = [
        "ssh",
        "-i",
        str(key_path),
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-o",
        f"UserKnownHostsFile={KNOWN_HOSTS_PATH}",
        "-o",
        "ConnectTimeout=5",
        "-o",
        "LogLevel=ERROR",
        f"{username}@{clean_ip}",
        command,
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        dur = int((time.monotonic() - start) * 1000)
        return {
            "hostname": hostname,
            "ip": clean_ip,
            "ok": res.returncode == 0,
            "exit_code": res.returncode,
            "stdout": res.stdout.strip(),
            "stderr": res.stderr.strip(),
            "duration_ms": dur,
        }
    except subprocess.TimeoutExpired:
        dur = int((time.monotonic() - start) * 1000)
        return {
            "hostname": hostname,
            "ip": clean_ip,
            "ok": False,
            "exit_code": -1,
            "stdout": "",
            "stderr": f"Délai dépassé ({timeout}s).",
            "duration_ms": dur,
        }
    except OSError as exc:
        dur = int((time.monotonic() - start) * 1000)
        return {
            "hostname": hostname,
            "ip": clean_ip,
            "ok": False,
            "exit_code": -1,
            "stdout": "",
            "stderr": str(exc),
            "duration_ms": dur,
        }


def exec_ssh_batch(
    keys_dir: Path,
    targets: List[Dict[str, str]],
    username: str,
    command: str,
    timeout: int = 15,
    ttl_seconds: int = 60,
) -> List[Dict[str, Any]]:
    """Signe un certificat éphémère et exécute `command` en parallèle sur `targets`."""
    if not targets:
        return []

    uname = (username or "").strip().lower()
    tmp_dir = Path(tempfile.mkdtemp(prefix="lyux-ssh-batch-"))
    try:
        eph_priv, _ = issue_ephemeral_cert(keys_dir, uname, ttl_seconds=ttl_seconds, work_dir=tmp_dir)
        results: List[Dict[str, Any]] = []
        workers = min(16, max(1, len(targets)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(
                    exec_ssh_on_host,
                    t["hostname"],
                    t.get("ip", ""),
                    uname,
                    command,
                    eph_priv,
                    timeout,
                ): t["hostname"]
                for t in targets
            }
            for fut in as_completed(futures):
                results.append(fut.result())
        order = {t["hostname"]: idx for idx, t in enumerate(targets)}
        results.sort(key=lambda r: order.get(r["hostname"], 9999))
        return results
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
