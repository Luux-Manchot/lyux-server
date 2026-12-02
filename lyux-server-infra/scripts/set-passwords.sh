#!/usr/bin/env bash
set -euo pipefail

# Les mots de passe de lab ne doivent jamais être codés en dur dans le dépôt.
# Génère un mot de passe aléatoire unique par compte et impose le changement au premier login.
if [ "${LYUX_ALLOW_LAB_USERS:-0}" != "1" ]; then
    echo "Refus: définir LYUX_ALLOW_LAB_USERS=1 uniquement en environnement de lab isolé." >&2
    exit 1
fi

for user in lucas.martin emma.bernard hugo.dubois lea.thomas thomas.durand sophie.leroy alain.direction claire.viesco admin.lyux; do
    gen_pw="$(openssl rand -base64 18)"
    printf '%s:%s\n' "$user" "$gen_pw" | chpasswd
    chage -d 0 "$user"
done

echo "Passwords generated and rotated on LyuX-Server (must change at first login)."
