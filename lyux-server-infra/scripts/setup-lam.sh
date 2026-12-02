#!/usr/bin/env bash
# ==============================================================================
# Script de Déploiement du Profil LDAP Account Manager (LAM) LyuX
# Emplacement cible : lyux-server-infra/scripts/setup-lam.sh
# ==============================================================================
set -euo pipefail

echo "======================================================================"
echo "🐧 Déploiement et Configuration de LDAP Account Manager (LAM)"
echo "======================================================================"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_DIR="${SCRIPT_DIR}/../configs/lam"
COMPOSE_DIR="${SCRIPT_DIR}/.."

# 1. Vérification des fichiers sources
if [ ! -f "${CONFIG_DIR}/config.cfg" ] || [ ! -f "${CONFIG_DIR}/lyux.conf" ]; then
    echo "❌ Fichiers config.cfg ou lyux.conf introuvables dans ${CONFIG_DIR}."
    exit 1
fi

echo "📋 1. Fichiers de configuration LAM détectés avec succès :"
ls -la "${CONFIG_DIR}"

# 2. Génération du hash {SSHA} et substitution du placeholder dans un fichier temporaire 0600
umask 077
LAM_TMP_CFG="$(mktemp /tmp/lyux_lam_cfg.XXXXXX)"
cleanup_lam() {
    rm -f "${LAM_TMP_CFG:-}"
}
trap cleanup_lam EXIT INT TERM

if [ -z "${LAM_ADMIN_PASSWORD:-}" ]; then
    LAM_SECRET_FILE="/etc/lyux/lam-master.secret"
    mkdir -p /etc/lyux
    chmod 700 /etc/lyux
    LAM_ADMIN_PASSWORD="$(openssl rand -base64 24)"
    printf '%s\n' "$LAM_ADMIN_PASSWORD" > "$LAM_SECRET_FILE"
    chmod 600 "$LAM_SECRET_FILE"
    echo "🔐 Secret maître LAM aléatoire généré dans ${LAM_SECRET_FILE} (rotation requise au 1er démarrage)."
fi

LAM_SSHA_HASH="$(python3 -c '
import base64, hashlib, os, sys
pw = os.environ["LAM_ADMIN_PASSWORD"].encode("utf-8")
salt = os.urandom(4)
digest = hashlib.sha1(pw + salt).digest()
print("{SSHA}" + base64.b64encode(digest + salt).decode("ascii"))
')"

python3 - "${CONFIG_DIR}/config.cfg" "${LAM_TMP_CFG}" "${LAM_SSHA_HASH}" << 'PYEOF'
import sys
from pathlib import Path
src, dst, h = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
dst.write_text(src.read_text(encoding="utf-8").replace("@@LAM_MASTER_PASSWORD_HASH@@", h), encoding="utf-8")
PYEOF
chmod 600 "${LAM_TMP_CFG}"

# 3. Vérification et injection dans le volume persistant Docker lam_data
CONTAINER_NAME="lyux-lam"

if command -v docker >/dev/null 2>&1 && docker ps -a --format '{{.Names}}' | grep -q "^${CONTAINER_NAME}$"; then
    echo "🐳 2. Injection des configurations dans le conteneur ${CONTAINER_NAME}..."
    docker exec "${CONTAINER_NAME}" mkdir -p /var/lib/ldap-account-manager/config/profiles
    docker cp "${LAM_TMP_CFG}" "${CONTAINER_NAME}:/var/lib/ldap-account-manager/config/config.cfg"
    docker cp "${CONFIG_DIR}/lyux.conf" "${CONTAINER_NAME}:/var/lib/ldap-account-manager/config/profiles/lyux.conf"
    
    # Ajustement des permissions au propriétaire web (www-data / 33:33)
    docker exec "${CONTAINER_NAME}" chown -R 33:33 /var/lib/ldap-account-manager/config
    docker exec "${CONTAINER_NAME}" chmod 640 /var/lib/ldap-account-manager/config/config.cfg
    docker exec "${CONTAINER_NAME}" chmod 640 /var/lib/ldap-account-manager/config/profiles/lyux.conf

    echo "🔄 3. Redémarrage du conteneur ${CONTAINER_NAME}..."
    docker restart "${CONTAINER_NAME}"
    echo "✅ Profil LyuX appliqué et conteneur redémarré."
else
    echo "ℹ️ Le conteneur ${CONTAINER_NAME} n'est pas encore en cours d'exécution."
    echo "👉 Les fichiers sont prêts dans ${CONFIG_DIR} (placeholder conservé en Git)."
fi

# 3. Test de connectivité HTTP sur le port direct 8082
LAM_PORT="${LAM_HTTP_PORT:-8082}"
echo "🌐 4. Vérification de l'accès au service LAM (Port ${LAM_PORT})..."
if command -v curl >/dev/null 2>&1; then
    if curl -s -f -o /dev/null "http://localhost:${LAM_PORT}/" 2>/dev/null; then
        echo "✅ LAM répond favorablement sur http://localhost:${LAM_PORT}/"
    else
        echo "ℹ️ LAM sera accessible dès le démarrage de la pile Docker Compose (docker compose up -d)."
    fi
fi

echo "======================================================================"
echo "🎉 Déploiement du profil LAM LyuX achevé avec succès !"
echo "======================================================================"
