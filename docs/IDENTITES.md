# Identités LyuX — une seule source de vérité

> **Étape 1 du plan qualité.** Flux cible :
>
> ```
> Samba AD ──► SSSD (postes)      ──► login système
>          ──► API /auth/login    ──► table `users` (RBAC)
> ```

## 1. Le problème constaté

Avant cette étape, un compte pouvait exister à **cinq** endroits :

| # | Source | Mécanisme | Verdict |
|---|---|---|---|
| 1 | **Samba AD** | `scripts/setup-samba-ad.sh`, édité par LAM | ✅ source retenue |
| 2 | **Table `users` FastAPI** | PBKDF2 local vérifié par `login()` | ❌ 2ᵉ magasin d'identifiants |
| 3 | **Comptes shell du serveur** | `scripts/set-passwords.sh` → `chpasswd` | ❌ 3ᵉ magasin d'identifiants |
| 4 | **Keycloak** | `profiles: ["sso"]`, **jamais câblé** | ❌ retiré (cette étape) |
| 5 | **LAM** | UI web qui écrit **dans** Samba AD | ⚠️ éditeur, pas un magasin |

Côté postes, la migration SSSD était **inachevée** : `enrollment_client.py`
référençait encore `extrausers`, `nss_user_sync.py` et `lyux-pam-*.sh` — tous
déjà supprimés du dépôt — et **réécrivait activement `/etc/nsswitch.conf` vers
`extrausers`** à chaque enrôlement réussi.

## 2. Ce qui a changé

### 2.1 Keycloak retiré

Aucun client OIDC n'était câblé nulle part : le service ne démarrait que si on
forçait `--profile sso`.

- `lyux-server-infra/docker-compose.yml` : service supprimé (**11 → 10 services**)
- `os-builder/tests/test_phase5_extensions.py` : le test devient une **garde**
  (`"keycloak" not in services`) contre toute réintroduction
- `lyux-server/tests/test_security_audit_p1.py` : contrainte `:?` retirée
- `lyux-server/docs/admin-panel-docker.md`, `PLAN_MODERNISATION_OPEN_SOURCE.md`

**LAM est conservée** : ce n'est pas une seconde source, c'est une *fenêtre
d'écriture* sur le même annuaire.

### 2.2 Postes : migration SSSD achevée

`lyux-desktop/applications/enrollment/src/enrollment_client.py` :

- supprimé `_install_pam_auth_hook`, les hooks `pam_exec`, l'écriture
  `extrausers` dans `nsswitch.conf`, le timer `lyux-nss-sync` ;
- supprimé le **doublon `_atomic_write_text`** ;
- `_configure_pam_nss_after_enrollment()` aligne désormais idempotemment sur
  `files sss systemd`, conformément au rôle Ansible `sssd-client`
  (`os-builder/lyux-ansible/roles/sssd-client/`).

`os-builder/lyux-desktop-profile/install-desktop-profile.sh` : bloc hook PAM
hérité retiré (inerte — le script cible n'existait plus).

### 2.3 API : « LDAP d'abord + repli bootstrap »

Nouveau module `lyux-server-api/src/ldap_auth.py` (+ dépendance `ldap3>=2.9.1`).

`POST /auth/login` distingue désormais **identité** et **droits** :

| Annuaire | Verdict | Comportement |
|---|---|---|
| non configuré (`LYUX_LDAP_URI` vide) | `None` | **repli local** — bootstrap, tests, pré-provisionnement |
| valide le couple | `True` | OK → contrôle RBAC |
| rejette le couple | `False` | **401 — aucun repli sur le mot de passe local** |
| configuré mais injoignable | exception | **503 — échec fermé** |

Puis, côté RBAC :

- identifiant absent de la table `users` → **403** (`Compte non provisionné`);
- compte désactivé → **403**.

> **Propriété de sécurité centrale :** un rejet de l'annuaire ne retombe
> **jamais** sur le mot de passe local. Sans cela, la table `users` resterait un
> second magasin d'identifiants — exactement ce que l'étape 1 élimine.

**Bug latent corrigé au passage :** `routers/admin.py` appelait
`logging.getLogger(...)` (lignes 200/216) sans `import logging` → `NameError`
dans les gestionnaires d'exception d'écriture de `admin_state`.

## 3. Critères d'acceptation (exécutables)

```bash
# AC1 — aucun second IdP dans la pile
python -c "import yaml;s=yaml.safe_load(open('lyux-server/lyux-server-infra/docker-compose.yml'))['services'];assert 'keycloak' not in s, 'keycloak réintroduit';print('OK —', len(s), 'services')"

# AC2 — aucun mécanisme de compte local hérité sur les postes
cd lyux-desktop && python -m pytest tests/test_sssd_migration_non_regression.py -q
#   attendu : 1 passed

# AC3 — l'annuaire tranche, sans bypass local
cd ../lyux-server && python -m pytest tests/test_ldap_source_unique.py -q
#   attendu : 15 passed
#   couvre : rejet annuaire → 401, injoignable → 503,
#            non configuré → repli local, valide sans RBAC → 403

# AC4 — suites complètes des 3 dépôts
cd ../lyux-desktop  && python -m pytest tests -q   # 39 passed
cd ../os-builder    && python -m pytest tests -q   # 172 passed, 24 skipped
cd ../lyux-server   && python -m pytest tests -q   # 287 passed
```

### AC5 — validation sur le laboratoire (requiert la VM)

> Non exécutable depuis la machine de développement : la VM n'a pas été
> touchée. **À faire avant d'activer `LYUX_LDAP_URI`.**

**Étape A — vérifier les hypothèses du schéma** — ✅ **FAITE le 10/12/2026**
sur `LyuX-Server-Latest` (Samba AD 4.22.11 provisionné pour l'occasion,
compte de test `alice.test`). Résultats mesurés, pas déduits :

| Question | Mesure | Verdict |
|---|---|---|
| RDN d'un compte réel | `CN=Alice Test,CN=Users,DC=lyux,DC=lan` | **`CN=`**, jamais `uid=` |
| `cn` == `sAMAccountName` ? | `sAMAccountName=alice.test` → `CN=Alice Test` | **NON** — `cn` vaut le **nom complet** |
| Où vont les comptes `samba-tool` ? | `CN=Users` (conteneur AD) | **pas** dans `ou=utilisateurs` |
| Recherche anonyme | `operationsError 00002020` | **refusée** |
| Bind simple non chiffré | `strongerAuthRequired` « Transport encryption required » | **refusé** → **LDAPS obligatoire** |

Formes de bind acceptées, dans l'ordre testé :

```
CN=alice.test,CN=Users,...   -> invalidCredentials   (cn ≠ login)
alice.test@lyux.lan          -> OK                   ← UPN
LYUX\alice.test              -> (non testé, échec précédent)
```

**Conséquences appliquées au code** (commits de l'étape 1) :

1. `LYUX_LDAP_SEARCH_BASE` par défaut est maintenant la **racine du domaine**
   et non `ou=utilisateurs,<base>` : en scope SUBTREE cela couvre `CN=Users`
   **et** toutes les OU. Le défaut précédent raterait tout compte créé à la
   main → 401 sur un compte valide.
2. Le gabarit `LYUX_LDAP_USER_DN_TEMPLATE` reste un **repli**, jamais la voie
   normale : il suppose `cn == sAMAccountName`, exact pour l'import CSV
   (`--use-username-as-cn`), faux pour `samba-tool user create`. Son usage
   est désormais loggé en `warning`, pas en `debug`.
3. `LYUX_LDAP_URI` doit être en `ldaps://` : la VM refuse tout bind en clair.

```bash
# Rejeu des mesures, depuis un hôte ayant un forward vers636 :
ldapsearch -H ldaps://localhost:1636 -b "DC=lyux,DC=lan" \
  -D "alice.test@lyux.lan" -w '<mdp>' \
  "(sAMAccountName=alice.test)" dn cn sAMAccountName
#   attendu : dn: CN=<nom complet>,CN=Users,DC=lyux,DC=lan
```

> ⚠️ **Le point reste ouvert côté droits** : la mesure a été faite en
> bindant avec le compte lui-même. `LYUX_LDAP_BIND_DN` doit être un compte
> autorisé à rechercher depuis la racine du domaine ; sinon la recherche
> échoue et l'on retombe sur le gabarit → 401. À vérifier à l'étape B.

**Étape B — login API :**

```bash
# Un compte existant dans Samba AD doit passer le login de l'API
curl -s -o /dev/null -w '%{http_code}\n' -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"<compte-ad>","password":"<mot-de-passe-ad>"}'
#   attendu : 200 si le compte existe aussi dans la table `users` (RBAC)
#   attendu : 403 si absent de la table RBAC (identité valide, droits absents)

# Un mauvais mot de passe doit rester 401, même pour un compte local valide
curl -s -o /dev/null -w '%{http_code}\n' -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"lyux-admin","password":"mauvais"}'
#   attendu : 401

# L'annuaire coupé doit donner 503, jamais 200 ni 401
#   (arreter samba-ad ou pointer LYUX_LDAP_URI sur un host injoignable)
#   attendu : 503
```

## 4. Revue de code — défauts trouvés et corrigés

Relecture du code de l'étape 1 en **cherchant des bugs**, avec vérification
expérimentale de `ldap3` (2.9.1) plutôt que sur mémoire. Quatre défauts
confirmés, tous corrigés en `64ec473` :

| # | Défaut | Symptôme réel | Correction |
|---|---|---|---|
| 1 | `_build_tls()` et `Server()` étaient **hors** du `try` qui convertit en `DirectoryUnavailable` | URI malformée → `LDAPInvalidServerError`, port hors bornes → `LDAPInvalidPortError` → **500** au lieu de 503 | construction enveloppée, `LDAPException`/`OSError` → `DirectoryUnavailable` |
| 2 | `float(LYUX_LDAP_TIMEOUT)` non intercepté | `LYUX_LDAP_TIMEOUT=cinq` → `ValueError` → **500** | extrait dans `_parse_timeout()` : invalide ou `<= 0` → `DirectoryUnavailable` |
| 3 | Filtre UPN : `userPrincipalName=<upn>@*` | Un utilisateur tapant `alice@lyux.lan` était **introuvable** → 401 sur un compte valide | égalité exacte si `@` présent, joker sinon |
| 4 | Gabarit DN par défaut `uid={username}` | Samba AD crée les comptes avec `--use-username-as-cn` → le DN réel est `CN=…` → **401** si la recherche échoue | défaut `CN={username},<search_base>` |

**Pourquoi ces défauts passaient inaperçus :** les 15 tests initiaux
patchaient `ldap3.Server` **et** `ldap3.Tls` — ils contournent exactement le
code défaillant. Les 9 tests ajoutés (`test_ldap_source_unique.py`, 15 → 24)
n'utilisent pas ces patches sur les chemins d'erreur.

Vérifications expérimentales notables :
- `Tls()` **ne lève pas** pour un CA corrompu (le fichier passe le test
  d'existence, l'échec n'arrive qu'à la connexion) ;
- `LDAPSocketOpenError` est bien une sous-classe de `LDAPException`
  (l'ordre des `except` est correct) ;
- `ldap3` parse correctement `ldaps://host` → `host`, port 636, `ssl=True` ;
- `escape_filter_chars` / `escape_rdn` neutralisent l'injection de filtre
  (`a*)(uid=*` → `a\2a\29\28uid=\2a`).

> ⚠️ La recherche web était indisponible lors de cette revue (quota 402) :
> les vérifications ci-dessus reposent sur l'exécution locale de `ldap3`,
> pas sur la documentation en ligne.

## 5. Reste à faire (hors étape 1)

- [ ] **`set-passwords.sh`** crée encore des comptes **shell locaux** sur le
      serveur (`chpasswd`) — 3ᵉ magasin identifié au §1. À convertir en comptes
      Samba AD ou à supprimer.
- [ ] **Écriture des mots de passe locaux** : `routers/users.py` (l.115, 216) et
      `routers/control.py` (l.142) hachent toujours un mot de passe dans
      `users.password_hash`. Utile seulement en mode repli ; à verrouiller
      lorsque l'annuaire sera actif.
- [ ] **Provisioning RBAC** : aujourd'hui un compte présent dans l'annuaire mais
      absent de la table `users` reçoit un 403. Décider s'il faut
      l'auto-provisionner (avec quel rôle par défaut ?) ou imposer un
      provisioning explicite.
- [ ] **Valider AC5 sur le laboratoire** avant toute mise en production de
      `LYUX_LDAP_URI`.

## 6. Configuration de l'annuaire

| Variable | Défaut | Rôle |
|---|---|---|
| `LYUX_LDAP_URI` | *(vide = désactivé)* | `ldaps://server.lyux.lan` |
| `LYUX_LDAP_BASE` | `dc=lyux,dc=lan` | DN de base |
| `LYUX_LDAP_SEARCH_BASE` | racine de `LYUX_LDAP_BASE` | Base de recherche (SUBTREE). Racine = couvre `CN=Users` **et** toutes les OU |
| `LYUX_LDAP_BIND_DN` | *(vide)* | Compte de service pour la recherche |
| `LYUX_LDAP_BIND_PASSWORD` | *(vide)* | Mot de passe du compte de service |
| `LYUX_LDAP_USER_DN_TEMPLATE` | `CN={username},<search_base>` | **Repli seulement**, si la recherche échoue. Suppose `cn == sAMAccountName` : exact pour l'import CSV, faux pour `samba-tool user create` (étape A) |
| `LYUX_LDAP_CA_CERT` | `/usr/local/share/ca-certificates/lyux/lyux-ca.crt` | CA du domaine |
| `LYUX_LDAP_TLS_VALIDATE` | `require` | `none` = lab uniquement |
| `LYUX_LDAP_TIMEOUT` | `5` | Secondes |

La recherche LDAP couvre les sous-OU créées par `setup-samba-ad.sh`
(`ou=eleves`, `ou=enseignants`, `ou=viesco`, `ou=direction`). Sans compte de
service autorisé à rechercher, le module retombe sur le gabarit DN.

> ⚠️ **Ce module n'a pas été exerclé contre un annuaire Samba AD réel** — il est
> inactif tant que `LYUX_LDAP_URI` est vide, donc sans effet sur les
> environnements existants. Voir AC5.
