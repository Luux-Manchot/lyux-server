# Surface API LyuX (lyux-server-api)

Total des routes /api/* exposées : **140**.

| Méthode | Route | Consommateur principal |
| :--- | :--- | :--- |
| GET | /api/v1/admin/server/update | dmin-ui |
| POST | /api/v1/admin/server/update | dmin-ui |
| GET | /api/v1/apps | dmin-ui |
| POST | /api/v1/apps | dmin-ui |
| GET | /api/v1/apps/client | API / Cockpit (à exposer Phase 4 ou hors panel) |
| POST | /api/v1/apps/deploy | dmin-ui |
| GET | /api/v1/apps/store/details | dmin-ui |
| GET | /api/v1/apps/store/school | dmin-ui |
| GET | /api/v1/apps/store/search | dmin-ui |
| DELETE | /api/v1/apps/{app_id} | dmin-ui |
| PUT | /api/v1/apps/{app_id} | dmin-ui |
| POST | /api/v1/apps/{app_id}/check-update | dmin-ui |
| GET | /api/v1/apt-repo/dists/trixie/Release | Postes clients / OOBE (hors panel) |
| GET | /api/v1/apt-repo/dists/trixie/Release.ed25519 | Postes clients / OOBE (hors panel) |
| GET | /api/v1/apt-repo/dists/trixie/main/binary-amd64/Packages | Postes clients / OOBE (hors panel) |
| GET | /api/v1/apt-repo/dists/trixie/main/binary-amd64/Packages.gz | Postes clients / OOBE (hors panel) |
| GET | /api/v1/apt-repo/pool/main/{filename} | Postes clients / OOBE (hors panel) |
| POST | /api/v1/auth/login | dmin-ui |
| POST | /api/v1/auth/logout | dmin-ui |
| GET | /api/v1/auth/me | dmin-ui |
| GET | /api/v1/auth/sync | API / Cockpit (à exposer Phase 4 ou hors panel) |
| GET | /api/v1/bootstrap/status | dmin-ui |
| POST | /api/v1/bootstrap/supreme-admin | dmin-ui |
| GET | /api/v1/buildings | dmin-ui |
| POST | /api/v1/buildings | dmin-ui |
| GET | /api/v1/buildings/layout | dmin-ui |
| PUT | /api/v1/buildings/layout | dmin-ui |
| GET | /api/v1/buildings/order | dmin-ui |
| POST | /api/v1/buildings/order | dmin-ui |
| PUT | /api/v1/buildings/order | dmin-ui |
| DELETE | /api/v1/buildings/{building_id} | dmin-ui |
| GET | /api/v1/classes | dmin-ui |
| POST | /api/v1/classes | dmin-ui |
| POST | /api/v1/classes/assign-teacher | API / Cockpit (à exposer Phase 4 ou hors panel) |
| POST | /api/v1/classes/subgroups | API / Cockpit (à exposer Phase 4 ou hors panel) |
| POST | /api/v1/classes/{class_id}/members | dmin-ui |
| PUT | /api/v1/classes/{class_id}/tags | dmin-ui |
| GET | /api/v1/client/desktop-policy | Postes clients / OOBE (hors panel) |
| GET | /api/v1/client/profile-manifest | Postes clients / OOBE (hors panel) |
| GET | /api/v1/client/profile-report | Postes clients / OOBE (hors panel) |
| POST | /api/v1/client/profile-report | Postes clients / OOBE (hors panel) |
| GET | /api/v1/client/public-keys | Postes clients / OOBE (hors panel) |
| GET | /api/v1/client/ssh-ca | Postes clients / OOBE (hors panel) |
| GET | /api/v1/client/update-manifest | Postes clients / OOBE (hors panel) |
| GET | /api/v1/client/updates/policy | Postes clients / OOBE (hors panel) |
| POST | /api/v1/client/version-report | Postes clients / OOBE (hors panel) |
| GET | /api/v1/clients/storage-report | Postes clients / OOBE (hors panel) |
| POST | /api/v1/clients/storage-report | Postes clients / OOBE (hors panel) |
| POST | /api/v1/control/lock-room | dmin-ui |
| POST | /api/v1/control/reset-password | dmin-ui |
| POST | /api/v1/control/unlock-all | dmin-ui |
| POST | /api/v1/control/wake | dmin-ui |
| GET | /api/v1/dashboard/summary | dmin-ui |
| POST | /api/v1/enroll/check-hostname | Postes clients / OOBE (hors panel) |
| POST | /api/v1/enroll/client-enroll | Postes clients / OOBE (hors panel) |
| POST | /api/v1/enroll/generate-otp | Postes clients / OOBE (hors panel) |
| GET | /api/v1/enroll/roles | Postes clients / OOBE (hors panel) |
| GET | /api/v1/enroll/status/{client_id} | Postes clients / OOBE (hors panel) |
| GET | /api/v1/enroll/suggest-hostname | Postes clients / OOBE (hors panel) |
| POST | /api/v1/enroll/validate-otp | Postes clients / OOBE (hors panel) |
| GET | /api/v1/integrations/status | dmin-ui |
| GET | /api/v1/machines | dmin-ui |
| GET | /api/v1/machines/layout | dmin-ui |
| PUT | /api/v1/machines/layout | dmin-ui |
| DELETE | /api/v1/machines/{hostname} | dmin-ui |
| PUT | /api/v1/machines/{hostname}/meta | dmin-ui |
| PUT | /api/v1/machines/{hostname}/move | dmin-ui |
| POST | /api/v1/parc/enroll | API / Cockpit (à exposer Phase 4 ou hors panel) |
| POST | /api/v1/parc/enrollment-toggle | API / Cockpit (à exposer Phase 4 ou hors panel) |
| GET | /api/v1/parc/fleet-versions | API / Cockpit (à exposer Phase 4 ou hors panel) |
| GET | /api/v1/parc/inventory | dmin-ui |
| GET | /api/v1/parc/ssh/audit | dmin-ui |
| POST | /api/v1/parc/ssh/exec | dmin-ui |
| GET | /api/v1/parc/status | API / Cockpit (à exposer Phase 4 ou hors panel) |
| GET | /api/v1/profiles | dmin-ui |
| POST | /api/v1/profiles | dmin-ui |
| POST | /api/v1/profiles/assign | dmin-ui |
| GET | /api/v1/profiles/desktop-policy | dmin-ui |
| PUT | /api/v1/profiles/desktop-policy | dmin-ui |
| POST | /api/v1/profiles/pilot | dmin-ui |
| POST | /api/v1/profiles/preview | dmin-ui |
| GET | /api/v1/profiles/resolve | API / Cockpit (à exposer Phase 4 ou hors panel) |
| POST | /api/v1/profiles/unassign | dmin-ui |
| GET | /api/v1/profiles/welcome-app/default | dmin-ui |
| DELETE | /api/v1/profiles/{profile_id} | dmin-ui |
| POST | /api/v1/profiles/{profile_id}/reset | dmin-ui |
| GET | /api/v1/releases | dmin-ui |
| POST | /api/v1/releases | dmin-ui |
| GET | /api/v1/releases/audit | dmin-ui |
| POST | /api/v1/releases/keys/rotate | dmin-ui |
| PUT | /api/v1/releases/policy | dmin-ui |
| POST | /api/v1/releases/{release_id}/publish | dmin-ui |
| POST | /api/v1/releases/{release_id}/revoke | dmin-ui |
| POST | /api/v1/releases/{release_id}/rollback | dmin-ui |
| POST | /api/v1/releases/{release_id}/sign | dmin-ui |
| GET | /api/v1/roles | dmin-ui |
| POST | /api/v1/roles | dmin-ui |
| PUT | /api/v1/roles/permissions | dmin-ui |
| DELETE | /api/v1/roles/{role_id} | dmin-ui |
| POST | /api/v1/rollover/apply | API / Cockpit (à exposer Phase 4 ou hors panel) |
| POST | /api/v1/rollover/simulate | API / Cockpit (à exposer Phase 4 ou hors panel) |
| GET | /api/v1/rooms | dmin-ui |
| POST | /api/v1/rooms | dmin-ui |
| GET | /api/v1/rooms/layout | dmin-ui |
| PUT | /api/v1/rooms/layout | dmin-ui |
| DELETE | /api/v1/rooms/{room_id} | dmin-ui |
| GET | /api/v1/sessions/active | dmin-ui |
| POST | /api/v1/sessions/login-check | Sessions / SDDM (hors panel) |
| POST | /api/v1/sessions/logout | Sessions / SDDM (hors panel) |
| GET | /api/v1/settings | API / Cockpit (à exposer Phase 4 ou hors panel) |
| POST | /api/v1/settings | API / Cockpit (à exposer Phase 4 ou hors panel) |
| GET | /api/v1/setup | dmin-ui |
| POST | /api/v1/setup | dmin-ui |
| POST | /api/v1/students/change-class | API / Cockpit (à exposer Phase 4 ou hors panel) |
| POST | /api/v1/system/maintenance-password | API / Cockpit (à exposer Phase 4 ou hors panel) |
| GET | /api/v1/system/metrics | dmin-ui |
| GET | /api/v1/system/settings | dmin-ui |
| POST | /api/v1/system/settings | dmin-ui |
| POST | /api/v1/system/updates/apply | dmin-ui |
| GET | /api/v1/system/updates/check | dmin-ui |
| GET | /api/v1/tags | dmin-ui |
| POST | /api/v1/tags | dmin-ui |
| DELETE | /api/v1/tags/{tag_name} | dmin-ui |
| PUT | /api/v1/tags/{tag_name} | dmin-ui |
| POST | /api/v1/tags/{tag_name}/members | dmin-ui |
| GET | /api/v1/themes | dmin-ui |
| POST | /api/v1/themes | dmin-ui |
| GET | /api/v1/themes/store/search | dmin-ui |
| DELETE | /api/v1/themes/{theme_id} | dmin-ui |
| PATCH | /api/v1/themes/{theme_id} | dmin-ui |
| POST | /api/v1/tickets | API / Cockpit (à exposer Phase 4 ou hors panel) |
| GET | /api/v1/updates/policy | dmin-ui |
| POST | /api/v1/updates/policy | dmin-ui |
| PUT | /api/v1/updates/policy | dmin-ui |
| POST | /api/v1/updates/policy/check | dmin-ui |
| GET | /api/v1/users | dmin-ui |
| POST | /api/v1/users/create | dmin-ui |
| POST | /api/v1/users/import-csv | dmin-ui |
| DELETE | /api/v1/users/{username} | dmin-ui |
| PUT | /api/v1/users/{username} | dmin-ui |
