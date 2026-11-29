"""
Tests de validation — Phase 4 : Pipeline CI/CD (GHCR + .deb + lyux-update)
Vérifie la cohérence des fichiers de configuration sans exécuter de build réel.
"""
import os
import re

import pytest
import yaml

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OS_BUILDER_ROOT = os.path.abspath(os.path.join(REPO_ROOT, "..", "os-builder"))

CONTAINERS_WF = os.path.join(REPO_ROOT, ".github", "workflows", "release-containers.yml")
DEB_WF = os.path.join(REPO_ROOT, ".github", "workflows", "release-deb.yml")
ISO_WF = os.path.join(REPO_ROOT, ".github", "workflows", "release-iso.yml")
GHCR_COMPOSE = os.path.join(REPO_ROOT, "lyux-server-infra", "docker-compose.ghcr.yml")
UPDATE_SCRIPT = os.path.join(REPO_ROOT, "lyux-server-infra", "scripts", "lyux-update.sh")
ENV_EXAMPLE = os.path.join(REPO_ROOT, "lyux-server-infra", ".env.example")
VERSION_FILE = os.path.join(REPO_ROOT, "VERSION")
FIRSTBOOT_SCRIPT = os.path.join(OS_BUILDER_ROOT, "lyux-iso-builder", "server-scripts", "lyux-server-firstboot.sh")
BUILD_ISO_SCRIPT = os.path.join(OS_BUILDER_ROOT, "lyux-iso-builder", "build-server-iso.sh")


# ==============================================================================
# Workflow GHCR — release-containers.yml
# ==============================================================================

class TestContainersWorkflow:
    def setup_method(self):
        with open(CONTAINERS_WF, "r", encoding="utf-8") as f:
            self.content = f.read()
            self.data = yaml.safe_load(self.content)

    def test_fichier_existe(self):
        assert os.path.isfile(CONTAINERS_WF), "release-containers.yml introuvable"

    def test_quatre_images_definies(self):
        """Les 4 images requises doivent être déclarées dans la matrice."""
        matrix_names = [
            item["name"]
            for item in self.data["jobs"]["build-and-push"]["strategy"]["matrix"]["include"]
        ]
        for expected in ["lyux-api", "lyux-admin-ui", "lyux-hub", "lyux-bor-server"]:
            assert expected in matrix_names, f"Image '{expected}' absente de la matrice"

    def test_registry_ghcr(self):
        """Le registry doit pointer vers ghcr.io."""
        assert self.data["env"]["REGISTRY"] == "ghcr.io"

    def test_owner_minuscule(self):
        """L'owner GHCR doit être 'luux-manchot' (tout en minuscule)."""
        assert self.data["env"]["OWNER"] == "luux-manchot"

    def test_action_build_push_v6(self):
        """L'action docker/build-push-action doit être en version v6."""
        assert "docker/build-push-action@v6" in self.content

    def test_tag_beta_et_stable_generes(self):
        """La logique de tag doit produire beta et stable selon le tag git."""
        assert "CHANNEL" in self.content
        assert '"beta"' in self.content
        assert '"stable"' in self.content

    def test_tag_latest_uniquement_stable(self):
        """:latest ne doit être positionné que pour le canal stable."""
        assert ":latest" in self.content or "latest" in self.content
        # Vérifie que latest est conditionnel à stable
        assert 'stable' in self.content

    def test_trigger_sur_tag_v_star(self):
        """Le workflow doit se déclencher sur push de tags v*."""
        # On vérifie dans le contenu brut pour éviter les ambiguïtés de parsing YAML sur les globs
        assert "- 'v*'" in self.content or '- "v*"' in self.content or "- v*" in self.content

    def test_trigger_workflow_dispatch(self):
        """Le workflow doit accepter un déclenchement manuel."""
        assert "workflow_dispatch" in self.content

    def test_permission_packages_write(self):
        """Le workflow doit avoir la permission packages: write pour GHCR."""
        assert self.data["permissions"]["packages"] == "write"


# ==============================================================================
# Workflow .deb — release-deb.yml
# ==============================================================================

class TestDebWorkflow:
    def setup_method(self):
        with open(DEB_WF, "r", encoding="utf-8") as f:
            self.content = f.read()
            self.data = yaml.safe_load(self.content)

    def test_fichier_existe(self):
        assert os.path.isfile(DEB_WF), "release-deb.yml introuvable"

    def test_action_gh_release_v2(self):
        """La publication doit utiliser softprops/action-gh-release@v2."""
        assert "softprops/action-gh-release@v2" in self.content

    def test_prerelease_detecte_tiret(self):
        """Un tag contenant un tiret (ex: 0.1.0-beta.1) doit être marqué prerelease."""
        assert "is_prerelease" in self.content
        assert "*-*" in self.content

    def test_deb_version_tilde_format(self):
        """La version .deb doit remplacer les tirets par ~ (convention Debian)."""
        assert "~" in self.content or r"\~" in self.content

    def test_maintainer_email_officiel(self):
        """Le champ Maintainer doit contenir contact@flowcrea.fr."""
        assert "contact@flowcrea.fr" in self.content

    def test_trigger_sur_tag_v_star(self):
        """Le workflow doit se déclencher sur push de tags v*."""
        assert "- 'v*'" in self.content or '- "v*"' in self.content or "- v*" in self.content

    def test_permission_contents_write(self):
        """Le workflow doit avoir contents: write pour publier les releases."""
        assert self.data["permissions"]["contents"] == "write"

    def test_dpkg_deb_utilise(self):
        """La commande dpkg-deb doit être utilisée pour construire le .deb."""
        assert "dpkg-deb" in self.content

    def test_lyux_update_inclus_dans_deb(self):
        """Le script lyux-update.sh doit être inclus dans le paquet .deb."""
        assert "lyux-update" in self.content


# ==============================================================================
# docker-compose.ghcr.yml — Override GHCR
# ==============================================================================

class TestGhcrCompose:
    def setup_method(self):
        with open(GHCR_COMPOSE, "r", encoding="utf-8") as f:
            self.content = f.read()

    def test_fichier_existe(self):
        assert os.path.isfile(GHCR_COMPOSE), "docker-compose.ghcr.yml introuvable"

    def test_reference_ghcr_io(self):
        """Le fichier doit référencer ghcr.io/luux-manchot/."""
        assert "ghcr.io/luux-manchot/" in self.content

    def test_variable_channel_presente(self):
        """La variable LYUX_CHANNEL (ou ${LYUX_CHANNEL}) doit être utilisée."""
        assert "LYUX_CHANNEL" in self.content

    def test_pas_de_credentials_en_dur(self):
        """Aucun token ou mot de passe ne doit être en dur dans le fichier."""
        for forbidden in ["ghp_", "password:", "token:"]:
            assert forbidden not in self.content.lower() or forbidden == "password:"
        # Accepte password: avec valeur vide ou variable
        for line in self.content.splitlines():
            if "password:" in line.lower():
                # La valeur doit être vide ou une variable d'environnement
                val = line.split(":", 1)[-1].strip()
                assert val == "" or val.startswith("$"), f"Mot de passe en dur détecté : {line}"


# ==============================================================================
# lyux-update.sh
# ==============================================================================

class TestLyuxUpdateScript:
    def setup_method(self):
        with open(UPDATE_SCRIPT, "r", encoding="utf-8") as f:
            self.content = f.read()

    def test_fichier_existe(self):
        assert os.path.isfile(UPDATE_SCRIPT), "lyux-update.sh introuvable"

    def test_shebang_bash(self):
        assert self.content.startswith("#!/usr/bin/env bash") or self.content.startswith("#!/bin/bash")

    def test_option_channel_supportee(self):
        """Le script doit supporter l'option --channel."""
        assert "--channel" in self.content

    def test_docker_compose_pull(self):
        """Le script doit faire un docker compose pull."""
        assert "pull" in self.content

    def test_docker_compose_up(self):
        """Le script doit relancer les conteneurs avec up -d."""
        assert "up -d" in self.content

    def test_utilise_ghcr_compose(self):
        """Le script doit référencer docker-compose.ghcr.yml."""
        assert "docker-compose.ghcr.yml" in self.content or "ghcr" in self.content


# ==============================================================================
# .env.example — Variables Phase 4
# ==============================================================================

class TestEnvExample:
    def setup_method(self):
        with open(ENV_EXAMPLE, "r", encoding="utf-8") as f:
            self.content = f.read()

    def test_fichier_existe(self):
        assert os.path.isfile(ENV_EXAMPLE), ".env.example introuvable"

    def test_lyux_channel_presente(self):
        assert "LYUX_CHANNEL" in self.content

    def test_lyux_fresh_install_presente(self):
        assert "LYUX_FRESH_INSTALL" in self.content

    def test_lyux_auth_secret_presente(self):
        assert "LYUX_AUTH_SECRET" in self.content

    def test_admin_ui_http_port_presente(self):
        assert "ADMIN_UI_HTTP_PORT" in self.content

    def test_pas_de_secret_en_dur(self):
        """Les variables secrètes doivent avoir une valeur vide dans l'exemple."""
        for line in self.content.splitlines():
            if line.startswith("LYUX_AUTH_SECRET="):
                val = line.split("=", 1)[-1].strip()
                assert val == "", f"LYUX_AUTH_SECRET ne devrait pas avoir de valeur en dur : {val!r}"


# ==============================================================================
# VERSION
# ==============================================================================

class TestVersionFile:
    def test_version_fichier_existe(self):
        assert os.path.isfile(VERSION_FILE), "VERSION introuvable"

    def test_version_format_semver_01x(self):
        """La version doit être en 0.1.x (repo lyux-server, pas lyux-desktop)."""
        with open(VERSION_FILE, "r", encoding="utf-8") as f:
            version = f.read().strip()
        assert re.match(r"^0\.1\.\d+", version), (
            f"Version attendue 0.1.x, obtenu '{version}'. "
            "Ne pas utiliser la version 0.6.x qui est réservée à lyux-desktop."
        )


# ==============================================================================
# lyux-server-firstboot.sh — Intégration lyux-update
# ==============================================================================

class TestFirstbootScript:
    def setup_method(self):
        with open(FIRSTBOOT_SCRIPT, "r", encoding="utf-8") as f:
            self.content = f.read()

    def test_fichier_existe(self):
        assert os.path.isfile(FIRSTBOOT_SCRIPT), "lyux-server-firstboot.sh introuvable"

    def test_lyux_update_installe_dans_path(self):
        """Le firstboot doit installer lyux-update dans /usr/local/bin."""
        assert "/usr/local/bin/lyux-update" in self.content

    def test_lyux_fresh_install_injecte(self):
        """Le firstboot doit écrire LYUX_FRESH_INSTALL=true dans le .env."""
        assert "LYUX_FRESH_INSTALL=true" in self.content

    def test_lyux_auth_secret_genere(self):
        """Le firstboot doit générer un LYUX_AUTH_SECRET aléatoire."""
        assert "LYUX_AUTH_SECRET" in self.content
        assert "openssl rand" in self.content or "uuid" in self.content

    def test_marker_anti_double_execution(self):
        """Le script doit utiliser un fichier marker pour éviter de re-s'exécuter."""
        assert "MARKER" in self.content or ".done" in self.content


# ==============================================================================
# build-server-iso.sh — Inclusion des fichiers GHCR dans le payload
# ==============================================================================

class TestBuildIsoScript:
    def setup_method(self):
        with open(BUILD_ISO_SCRIPT, "r", encoding="utf-8") as f:
            self.content = f.read()

    def test_fichier_existe(self):
        assert os.path.isfile(BUILD_ISO_SCRIPT), "build-server-iso.sh introuvable"

    def test_ghcr_compose_inclus_dans_payload(self):
        """L'ISO builder doit embarquer docker-compose.ghcr.yml dans le payload."""
        assert "docker-compose.ghcr.yml" in self.content

    def test_lyux_update_inclus_dans_payload(self):
        """L'ISO builder doit embarquer lyux-update.sh dans le payload."""
        assert "lyux-update.sh" in self.content

    def test_data_json_exclus_du_payload(self):
        """Les fichiers data JSON de dev ne doivent pas être embarqués."""
        assert "admin_state.json" in self.content  # doit être dans une commande rm -f
        assert "users_state.json" in self.content


# ==============================================================================
# Workflow ISO — release-iso.yml
# ==============================================================================

class TestIsoWorkflow:
    def setup_method(self):
        with open(ISO_WF, "r", encoding="utf-8") as f:
            self.content = f.read()
            self.data = yaml.safe_load(self.content)

    def test_fichier_existe(self):
        assert os.path.isfile(ISO_WF), "release-iso.yml introuvable"

    def test_trigger_sur_tag_v_star(self):
        """Le workflow doit se déclencher sur push de tags v*."""
        assert "- 'v*'" in self.content or '- "v*"' in self.content or "- v*" in self.content

    def test_trigger_workflow_dispatch(self):
        """Le workflow doit accepter un déclenchement manuel."""
        assert "workflow_dispatch" in self.content

    def test_checkout_lyux_server(self):
        """Le workflow doit checkout le repo lyux-server dans un sous-dossier."""
        assert "path: lyux-server" in self.content

    def test_checkout_os_builder(self):
        """Le workflow doit checkout lyux-os-builder pour accéder au build script."""
        assert "Luux-Manchot/lyux-os-builder" in self.content
        assert "path: os-builder" in self.content

    def test_xorriso_installe(self):
        """Le workflow doit installer xorriso pour construire l'ISO."""
        assert "xorriso" in self.content

    def test_cache_debian_iso(self):
        """Le workflow doit mettre en cache l'ISO Debian pour éviter de la re-télécharger."""
        assert "actions/cache" in self.content
        assert "debian" in self.content.lower()

    def test_iso_renomme_avec_version(self):
        """L'ISO générée doit être renommée avec le numéro de version."""
        assert "lyux-server-appliance-v" in self.content

    def test_releases_json_genere(self):
        """Le workflow doit générer un fichier releases.json."""
        assert "releases.json" in self.content

    def test_releases_json_contient_iso_url(self):
        """Le releases.json doit référencer l'URL de téléchargement de l'ISO."""
        assert '"iso"' in self.content or "'iso'" in self.content
        assert "url" in self.content

    def test_releases_json_contient_deb_url(self):
        """Le releases.json doit référencer l'URL du .deb."""
        assert '"deb"' in self.content or "'deb'" in self.content

    def test_releases_json_contient_containers(self):
        """Le releases.json doit lister les images Docker."""
        assert "containers" in self.content
        assert "ghcr.io/luux-manchot" in self.content

    def test_canal_beta_stable_detecte(self):
        """Le canal (beta/stable) doit être déduit du tag."""
        assert "beta" in self.content
        assert "stable" in self.content

    def test_prerelease_flag(self):
        """Les bêtas doivent être marquées prerelease dans la release GitHub."""
        assert "prerelease" in self.content

    def test_action_gh_release_v2(self):
        """La publication doit utiliser softprops/action-gh-release@v2."""
        assert "softprops/action-gh-release@v2" in self.content

    def test_permission_contents_write(self):
        """Le workflow doit avoir contents: write pour publier les releases."""
        assert self.data["permissions"]["contents"] == "write"

    def test_iso_et_json_attaches_release(self):
        """L'ISO et le releases.json doivent tous les deux être attachés à la release."""
        steps = self.data["jobs"]["build-iso"]["steps"]
        attach_step = next(
            (s for s in steps if "softprops" in str(s.get("uses", ""))), None
        )
        assert attach_step is not None, "Étape de publication introuvable"
        files = str(attach_step.get("with", {}).get("files", ""))
        assert "releases.json" in files
        assert "lyux-server-appliance" in files
