#!/usr/bin/env bash
# ==============================================================================
# Script de sauvegarde automatique 3-2-1 pour serveur LyuX
# Règle 3-2-1 : 3 copies, 2 supports différents, 1 hors-site
# ==============================================================================
set -euo pipefail
umask 077

BACKUP_DIR="/srv/backups/daily"
DATE=$(date +"%Y-%m-%d_%H-%M-%S")
TARGET_FILE="$BACKUP_DIR/lyux_backup_$DATE.tar.gz"
DUMP_FILE=""
MY_CNF_TMP=""
PASSPHRASE_TMP=""

cleanup() {
    rm -f "${DUMP_FILE:-}" "${MY_CNF_TMP:-}" "${PASSPHRASE_TMP:-}"
}
trap cleanup EXIT INT TERM

echo "💾 Démarrage de la sauvegarde quotidienne LyuX ($DATE)..."
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"

if [ -z "${GLPI_DB_ROOT_PASSWORD:-}" ]; then
    echo "Erreur: GLPI_DB_ROOT_PASSWORD doit être défini." >&2
    exit 1
fi
if [ -z "${BACKUP_ENCRYPTION_KEY_FILE:-}" ] && [ -z "${BACKUP_ENCRYPTION_KEY:-}" ]; then
    echo "Erreur: BACKUP_ENCRYPTION_KEY_FILE ou BACKUP_ENCRYPTION_KEY doit être défini pour chiffrer l'archive." >&2
    exit 1
fi

DUMP_FILE=$(mktemp /tmp/lyux_glpi_dump.XXXXXX.sql)
MY_CNF_TMP=$(mktemp /tmp/lyux_mycnf.XXXXXX)
chmod 600 "$DUMP_FILE" "$MY_CNF_TMP"
printf '[client]\nuser=root\npassword=%s\n' "$GLPI_DB_ROOT_PASSWORD" > "$MY_CNF_TMP"

# 1. Sauvegarde de la base MariaDB GLPI (sans mot de passe dans ps)
echo "📦 Dump de la base GLPI..."
docker exec -i lyux-glpi-db mariadb-dump --defaults-extra-file=/dev/stdin --all-databases < "$MY_CNF_TMP" > "$DUMP_FILE"

# 2. Sauvegarde de la configuration Samba et configurations système
echo "📦 Archivage et chiffrement AES-256 des configurations et bases de données..."
tar -czf "$TARGET_FILE" \
    /etc/samba \
    /etc/ldap \
    "$DUMP_FILE" \
    /srv/samba/administration \
    /srv/samba/profs
chmod 600 "$TARGET_FILE"

if [ -n "${BACKUP_ENCRYPTION_KEY_FILE:-}" ]; then
    PASSPHRASE_SRC="$BACKUP_ENCRYPTION_KEY_FILE"
else
    PASSPHRASE_TMP=$(mktemp /tmp/lyux_bkp_key.XXXXXX)
    chmod 600 "$PASSPHRASE_TMP"
    printf '%s' "$BACKUP_ENCRYPTION_KEY" > "$PASSPHRASE_TMP"
    PASSPHRASE_SRC="$PASSPHRASE_TMP"
fi

ENCRYPTED_FILE="${TARGET_FILE}.gpg"
gpg --batch --yes --symmetric --cipher-algo AES256 --passphrase-file "$PASSPHRASE_SRC" -o "$ENCRYPTED_FILE" "$TARGET_FILE"
rm -f "$TARGET_FILE"
chmod 600 "$ENCRYPTED_FILE"

# 3. Rétention locale : conserver les 7 derniers jours
echo "🧹 Nettoyage des anciennes sauvegardes locales (> 7 jours)..."
find "$BACKUP_DIR" -type f -name "lyux_backup_*.tar.gz.gpg" -mtime +7 -delete

echo "✅ Sauvegarde chiffrée réussie : $ENCRYPTED_FILE"
echo "👉 Prêt pour synchronisation rsync / Restic vers le NAS distant ou serveur hors-site."
