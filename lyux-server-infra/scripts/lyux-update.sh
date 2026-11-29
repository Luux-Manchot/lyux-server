#!/usr/bin/env bash
set -euo pipefail

INFRA_DIR="${LYUX_INFRA_DIR:-/opt/lyux/lyux-server-infra}"
CHANNEL="${LYUX_CHANNEL:-}"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --channel)
            CHANNEL="${2:-}"
            shift 2
            ;;
        *)
            echo "Usage: $0 [--channel beta|stable]" >&2
            exit 1
            ;;
    esac
done

cd "$INFRA_DIR"

if [ -z "$CHANNEL" ] && [ -f ".env" ]; then
    CHANNEL="$(grep -E '^LYUX_CHANNEL=' .env | tail -n1 | cut -d= -f2- || true)"
fi
CHANNEL="${CHANNEL:-beta}"

export LYUX_CHANNEL="$CHANNEL"
echo "🔄 Mise à jour de LyuX Server (canal : ${LYUX_CHANNEL})..."

if docker compose version >/dev/null 2>&1; then
    docker compose -f docker-compose.yml -f docker-compose.ghcr.yml pull
    docker compose -f docker-compose.yml -f docker-compose.ghcr.yml up -d
else
    docker-compose -f docker-compose.yml -f docker-compose.ghcr.yml pull
    docker-compose -f docker-compose.yml -f docker-compose.ghcr.yml up -d
fi

docker image prune -f >/dev/null 2>&1 || true
echo "✅ Mise à jour terminée sur le canal ${LYUX_CHANNEL}."
