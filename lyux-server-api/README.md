# 🌐 LyuX Control API & Server Plane
> **API REST centrale d'orchestration, de validation d'enrôlement et de gestion de parc (FastAPI).**

Backend de communication entre les postes clients (enrôlement, signalement, télémétrie) et l'infrastructure de l'établissement. Conteneurisé sous le nom `lyux-api` (port 8000) dans [`../lyux-server-infra/docker-compose.yml`](../lyux-server-infra/docker-compose.yml).

## 🚀 Fonctionnalités & endpoints (non exhaustif)

1. **Enrôlement & OTP**
   - `POST /api/v1/enroll/generate-otp`, `POST /api/v1/enroll/validate-otp`
   - `POST /api/v1/enroll/client-enroll`, `GET /api/v1/enroll/suggest-hostname`
   - `POST /api/v1/parc/enrollment-toggle` (`enrollment_enabled`, ADR-013)
2. **Salles, bâtiments et parc**
   - `GET/POST /api/v1/buildings`, `GET/POST /api/v1/rooms`, `GET /api/v1/machines`
3. **Classes & utilisateurs**
   - `GET /api/v1/classes`, `POST /api/v1/users/create`, `POST /api/v1/users/import-csv`
4. **Télémétrie, versions et applications**
   - `GET /api/v1/apps`, `POST /api/v1/apps/deploy`
   - `POST /api/v1/client/version-report`, `GET /api/v1/parc/fleet-versions`
5. **Intégrations**
   - `POST /api/v1/tickets` : pour l'instant **génère un identifiant local simulé**, sans appel GLPI.
   - `GET /api/v1/auth/sync` : lit `/etc/passwd`, `/etc/shadow` et `/etc/group` de l'hôte (à remplacer par LDAP avant exposition hors hôte).

> ⚠️ La migration SQLite est en cours. Les modèles et routes migrées utilisent `/app/data/lyux.db`, mais les données JSON existantes ne sont pas automatiquement importées au démarrage. **Ne déployer pas cette version sur la VM active avant backup, `alembic upgrade head` et validation/import des JSON.** Les catalogues et sous-systèmes non encore migrés peuvent encore conserver un état en mémoire/JSON.

## Migration locale / préparation d'upgrade

Le conteneur utilise explicitement le volume Docker `api_data:/app/data` via `LYUX_DATA_DIR=/app/data`.

Après sauvegarde vérifiée du volume et pendant une fenêtre d'administration, les étapes prévues sont:

```bash
docker compose build lyux-api
docker compose run --rm lyux-api alembic -c /app/alembic.ini upgrade head
docker compose run --rm lyux-api python /app/scripts/import_json_to_db.py --source-dir /app/data
```

La dernière commande est un **dry-run** par défaut. Examiner son rapport avant de relancer avec `--apply`; l'import crée un backup horodaté des JSON concernés et ne les supprime pas. Ne pas exécuter ces commandes sur la VM active avant sauvegarde complète du volume, revue du rapport et validation de la procédure de retour arrière.

Les commandes ci-dessus ne migrent que `Setup` et `User`. Les machines, OTP, tickets, sessions, rôles, releases et autres JSON/globals ne sont pas tous importés; la phase de migration correspondante doit être terminée avant de considérer SQLite comme la source unique de données.

## 💻 Démarrage local

```bash
cd lyux-server-api
pip install -r requirements.txt
uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload
```

Documentation interactive : `http://localhost:8000/docs`

## 📂 Structure

```
lyux-server-api/
├── Dockerfile                  # Image utilisée par docker-compose
├── requirements.txt
├── src/
│   ├── main.py                 # API, redirections Hub, preseed, inventory
│   ├── models.py               # Schémas Pydantic
│   └── config.py               # Variables d'environnement
└── README.md
```
