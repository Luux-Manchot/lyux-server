"""Verrouille l'installation Samba-AD côté hôte (hors conteneurs).

Constat AC5 sur LyuX-Server-Latest : Samba n'était pas installé, car
`init-server.sh` était appelé avec `--no-apt` et que son bloc APT ne
contenait ni `samba-ad-dc`, ni `winbind`, ni `krb5-user`. Le provisioning
AD était donc sauté sans erreur visible.

Ces tests lisent les scripts du dépôt, sans exiger Samba installé.
"""

from pathlib import Path

INFRA_SCRIPTS = Path(__file__).resolve().parents[1] / "lyux-server-infra" / "scripts"
INIT_SERVER = INFRA_SCRIPTS / "init-server.sh"
SETUP_SAMBA = INFRA_SCRIPTS / "setup-samba-ad.sh"


def test_init_server_installe_les_paquets_samba_ad():
    texte = INIT_SERVER.read_text(encoding="utf-8")
    for paquet in (
        "samba",
        "samba-ad-dc",
        "samba-common-bin",
        "winbind",
        "krb5-user",
        "smbclient",
        "acl",
        "attr",
    ):
        assert paquet in texte, f"init-server.sh n'installe pas {paquet}"


def test_setup_samba_echoue_clairement_sans_samba_tool():
    """Un échec explicite vaut mieux qu'un 'provisioning différé' silencieux."""
    texte = SETUP_SAMBA.read_text(encoding="utf-8")
    assert "command -v samba-tool" in texte
    assert "exit 1" in texte
    assert "provisioning AD différé" not in texte
