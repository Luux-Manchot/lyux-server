"""Verrouille smb.conf.ad-dc contre les parametres qui empechent le demarrage.

Mesure AC5 sur une instance Samba AD reelle (Samba 4.22.11, Debian trixie) :

  * `security = ADS` dans [global] fait echouer le daemon avec
        "Samba detected misconfigured 'server role' and exited",
        error code 22.
    Sur un AD DC, Samba impose lui-meme ADS ; le redire est refuse.
    Verifie par elimination sur la VM : sans ce parametre le service
    passe en `active`, avec il passe en `failed`.

  * `quotas = yes` est un parametre inconnu de Samba 4.22 : avertissement
    a chaque demarrage, aucune fonction.

Ces tests n'exigent pas Samba installe : ils lisent la config du depot.
"""

from pathlib import Path

CONF = (
    Path(__file__).resolve().parents[1]
    / "lyux-server-infra"
    / "configs"
    / "samba"
    / "smb.conf.ad-dc"
)


def _global_section() -> str:
    """Renvoie le bloc [global] du fichier (jusqu'a la section suivante)."""
    text = CONF.read_text(encoding="utf-8")
    assert "[global]" in text, "smb.conf.ad-dc n'a plus de section [global]"
    after = text.split("[global]", 1)[1]
    return after.split("\n[", 1)[0]


def test_config_existe():
    assert CONF.is_file(), f"configuration introuvable : {CONF}"


def test_server_role_est_ad_dc():
    glob = _global_section()
    assert "server role = active directory domain controller" in glob


def test_security_absent_du_global():
    """`security = ` doit rester ABSENT : Samba le refuse sur un AD DC."""
    glob = _global_section()
    for ligne in glob.splitlines():
        assert not ligne.strip().lower().startswith("security ="), (
            "Ne jamais ecrire 'security = ...' dans smb.conf.ad-dc : sur un "
            "AD DC, Samba impose ADS et refuse de demarrer "
            "(misconfigured 'server role', exit 22). "
            f"Ligne trouvee : {ligne.strip()}"
        )


def test_quotas_absent_du_global():
    """`quotas = ` est inconnu de Samba 4.22 : inutile, bruyant."""
    glob = _global_section()
    for ligne in glob.splitlines():
        assert not ligne.strip().lower().startswith("quotas ="), (
            "Parametre 'quotas' inconnu de Samba 4.22 : "
            f"ligne trouvee : {ligne.strip()}"
        )
