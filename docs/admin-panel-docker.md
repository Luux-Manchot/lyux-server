# Admin panel LyuX : Cockpit natif (9090) + Admin UI (8087) + Hub (8086)

## Architecture retenue

| Service | Port | URL / Route | Rôle exact |
| --- | --- | --- | --- |
| **`lyux-admin-ui`** | `8087` | `http://admin.lyux.lan` / `:8087` | **Unique panneau d'administration fonctionnelle** (React + Vite, `apps/admin-ui/server.mjs`). Proxifie `/api/*`, `/health`, `/docs`, `/openapi.json` vers `lyux-api:8000`. |
| **`lyux-hub`** | `8086` | `http://hub.lyux.lan` / `:8086` | **Portail d'entrée / aperçu des services du serveur** (nginx léger pointant vers Admin UI, LAM, GLPI, Uptime Kuma et docs API). |
| **Cockpit natif** | `9090` | `https://serveur:9090` | Administration système bas niveau de l'hôte uniquement (systemd, disques, réseau, firewall, journaux). Les 4 plugins Cockpit maison (`apps/cockpit/{discover,lyux,parc,users}`) ont été supprimés. |
| **LAM** | `8082` | `:8082` | Administration annuaire bas niveau Samba-AD / LDAP. |
| **GLPI** | `8085` | `:8085` | Inventaire de parc (`glpi-agent` sur les postes) et ticketing helpdesk. |
| **Keycloak** | `8090` | `:8090` (profil `sso`) | Fénération OIDC optionnelle via `docker compose --profile sso up -d`. |

```
Navigateur
  ├─ http://admin.lyux.lan (ou :8087) -> lyux-admin-ui (React/Vite) -> lyux-api:8000
  ├─ http://hub.lyux.lan   (ou :8086) -> lyux-hub (nginx portail)
  └─ https://serveur:9090             -> Cockpit natif (système hôte)
```

## Contenu du dépôt (`apps/`)

```
apps/
├─ admin-ui/             # Interface d'administration React + Vite (port 8087)
│  ├─ server.mjs         # Serveur Node + proxy /api -> lyux-api:8000
│  └─ src/               # Pages Dashboard, Parc, Profils, Utilisateurs, Logiciels, Paramètres
└─ hub/                  # Conteneur du portail d'entrée (port 8086)
   ├─ Dockerfile
   ├─ nginx.conf         # /api -> lyux-api, /docs -> OpenAPI
   └─ www/index.html     # Page d'entrée / liens services
```

## Lancement

Depuis `lyux-server-infra/` :

```bash
cp .env.example .env
docker compose up -d --build --remove-orphans
docker compose ps
```

## Actions restantes sur le serveur de production (`LyuX-Server`)

1. Mettre à jour les conteneurs et nettoyer les anciens services (ex. Bor) :
   ```bash
   cd /opt/lyux/lyux-server-infra
   docker compose up -d --remove-orphans
   ```
2. Supprimer les anciens volumes Bor devenus obsolètes :
   ```bash
   docker volume rm bor_db_data bor_pki
   ```
3. Clôturer l'issue GitHub `Luux-Manchot/lyux-server#34` une fois la bascule vérifiée en production.
