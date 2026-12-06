import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { Badge, Button, Card, PageActions } from '../../components.jsx'
import { Icon } from '../../icons.jsx'
import { api } from '../../api/client.js'
import './ParametresKde.css'

const ROLES = [
  { id: 'eleve', label: 'Élève' },
  { id: 'enseignant', label: 'Professeur' },
  { id: 'viesco', label: 'Vie scolaire' },
  { id: 'technicien', label: 'Technicien' },
]

const KDE_CATEGORIES = [
  {
    id: 'appearance',
    label: 'Apparence & Bureau',
    icon: 'eye',
    desc: 'Thèmes globaux, couleurs, fond d’écran et tableaux de bord Plasma',
    modules: [
      {
        id: 'kcm_lookandfeel',
        title: 'Thème global & Style',
        desc: 'Permet de changer le thème général (WhiteSur, Orchis, Breeze…).',
        icon: 'eye',
      },
      {
        id: 'kcm_colors',
        title: 'Couleurs & Icônes',
        desc: 'Modification de la palette de couleurs et des jeux d’icônes.',
        icon: 'sliders',
      },
      {
        id: 'kcm_wallpaper',
        title: 'Fond d’écran & Activités',
        desc: 'Changement du fond d’écran et création de bureaux virtuels/activités.',
        icon: 'monitor',
      },
      {
        id: 'kcm_panels',
        title: 'Tableaux de bord & Widgets',
        desc: 'Déplacement, ajout ou suppression des barres des tâches et widgets.',
        icon: 'layers',
      },
    ],
  },
  {
    id: 'security',
    label: 'Sécurité & Confidentialité',
    icon: 'lock',
    desc: 'Verrouillage d’écran et gestionnaire de mots de passe KDE',
    modules: [
      {
        id: 'kcm_screenlocker',
        title: 'Verrouillage de l’écran',
        desc: 'Délai de mise en veille verrouillée et apparence de l’écran de verrouillage.',
        icon: 'lock',
      },
      {
        id: 'kcm_kwallet',
        title: 'Portefeuille KDE (KWallet)',
        desc: 'Stockage local des mots de passe Wi-Fi et applications.',
        icon: 'key',
      },
    ],
  },
  {
    id: 'network',
    label: 'Réseau & Connectivité',
    icon: 'wifi',
    desc: 'Interfaces réseau, Wi-Fi, proxy établissement et Bluetooth',
    modules: [
      {
        id: 'kcm_networkmanagement',
        title: 'Connexions réseau (IP / Wi-Fi / DNS)',
        desc: 'Configuration Ethernet, Wi-Fi, VLAN et paramètres proxy.',
        icon: 'network',
      },
      {
        id: 'kcm_bluetooth',
        title: 'Bluetooth',
        desc: 'Activation du Bluetooth et appairage d’appareils.',
        icon: 'wifi',
      },
    ],
  },
  {
    id: 'system',
    label: 'Système & Comptes',
    icon: 'settings',
    desc: 'Utilisateurs locaux, écran de connexion SDDM, mises à jour, énergie et heure',
    modules: [
      {
        id: 'kcm_users',
        title: 'Utilisateurs & Comptes locaux',
        desc: 'Création, suppression ou modification des comptes sur le poste.',
        icon: 'users',
      },
      {
        id: 'kcm_sddm',
        title: 'Écran de connexion (SDDM)',
        desc: 'Configuration du gestionnaire de connexion graphique.',
        icon: 'shield',
      },
      {
        id: 'kcm_updates',
        title: 'Mises à jour du système',
        desc: 'Accès au module de mise à jour des logiciels KDE.',
        icon: 'download',
      },
      {
        id: 'kcm_powerdevil',
        title: 'Gestion de l’énergie',
        desc: 'Mise en veille automatique, extinction écran et profils batterie.',
        icon: 'zap',
      },
      {
        id: 'kcm_clock',
        title: 'Date et heure',
        desc: 'Fuseau horaire, serveur NTP et format de l’horloge.',
        icon: 'clock',
      },
    ],
  },
  {
    id: 'devices',
    label: 'Périphériques & Écrans',
    icon: 'monitor',
    desc: 'Écrans/vidéoprojecteurs, son, imprimantes, clavier et souris',
    modules: [
      {
        id: 'kcm_kscreen',
        title: 'Affichage & Vidéoprojecteur',
        desc: 'Résolution, fréquence, disposition multi-écrans et duplication.',
        icon: 'monitor',
      },
      {
        id: 'kcm_pulseaudio',
        title: 'Son & Périphériques audio',
        desc: 'Volume, sortie casque/haut-parleurs et microphone.',
        icon: 'activity',
      },
      {
        id: 'kcm_printer_manager',
        title: 'Imprimantes',
        desc: 'Consultation et gestion des files d’impression.',
        icon: 'file',
      },
      {
        id: 'kcm_keyboard_mouse',
        title: 'Clavier, Souris & Pavé tactile',
        desc: 'Disposition clavier, vitesse du pointeur et clic gauche/droit.',
        icon: 'sliders',
      },
    ],
  },
  {
    id: 'apps',
    label: 'Applications & Terminal',
    icon: 'cube',
    desc: 'Accès au terminal Konsole et boutique Discover',
    modules: [
      {
        id: 'action_shell_access',
        title: 'Accès Terminal / Shell depuis Plasma',
        desc: 'Autorise le lancement de commandes shell depuis le bureau KDE.',
        icon: 'server',
      },
      {
        id: 'action_discover',
        title: 'Boutique KDE Discover',
        desc: 'Accès à l’interface graphique Discover (hors catalogue LyuX).',
        icon: 'cube',
      },
    ],
  },
]

export default function ParametresKde({ notify, permissions = {} }) {
  const [activeCatId, setActiveCatId] = useState('appearance')
  const [search, setSearch] = useState('')
  const [kdeAccess, setKdeAccess] = useState({})
  const [saving, setSaving] = useState(false)

  const canManage = permissions['profiles.manage'] !== false

  const loadPolicy = useCallback(() => {
    api.getDesktopPolicy()
      .then((res) => {
        const acc = res?.desktop_policy?.kde_access
        if (acc && typeof acc === 'object') {
          setKdeAccess(acc)
        }
      })
      .catch((err) => notify(err.message || 'Impossible de charger les permissions KDE.', 'danger'))
  }, [notify])

  useEffect(() => {
    loadPolicy()
  }, [loadPolicy])

  const getRoleFlag = (modId, roleId) => {
    const entry = kdeAccess[modId]
    if (!entry || typeof entry !== 'object') return false
    return Boolean(entry[roleId])
  }

  const toggleRoleFlag = (modId, roleId) => {
    if (!canManage) return
    setKdeAccess((prev) => {
      const current = prev[modId] || { eleve: false, enseignant: false, viesco: false, technicien: false }
      return {
        ...prev,
        [modId]: {
          ...current,
          [roleId]: !current[roleId],
        },
      }
    })
  }

  const setModulePreset = (modId, mode) => {
    if (!canManage) return
    const presets = {
      none: { eleve: false, enseignant: false, viesco: false, technicien: false },
      staff: { eleve: false, enseignant: true, viesco: true, technicien: true },
      all: { eleve: true, enseignant: true, viesco: true, technicien: true },
    }
    setKdeAccess((prev) => ({ ...prev, [modId]: presets[mode] }))
  }

  const setCategoryPreset = (cat, mode) => {
    if (!canManage) return
    const presets = {
      none: { eleve: false, enseignant: false, viesco: false, technicien: false },
      staff: { eleve: false, enseignant: true, viesco: true, technicien: true },
      all: { eleve: true, enseignant: true, viesco: true, technicien: true },
    }
    setKdeAccess((prev) => {
      const next = { ...prev }
      for (const m of cat.modules) {
        next[m.id] = presets[mode]
      }
      return next
    })
  }

  const handleSave = async () => {
    setSaving(true)
    try {
      await api.updateDesktopPolicy({ kde_access: kdeAccess })
      notify('Permissions des paramètres KDE enregistrées et synchronisées.', 'success')
      loadPolicy()
    } catch (err) {
      notify(err.message || 'Erreur lors de la sauvegarde.', 'danger')
    } finally {
      setSaving(false)
    }
  }

  const activeCategory = KDE_CATEGORIES.find((c) => c.id === activeCatId) || KDE_CATEGORIES[0]

  const displayedModules = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return activeCategory.modules
    return KDE_CATEGORIES.flatMap((c) => c.modules).filter(
      (m) =>
        m.title.toLowerCase().includes(q) ||
        m.desc.toLowerCase().includes(q) ||
        m.id.toLowerCase().includes(q),
    )
  }, [activeCategory, search])

  return (
    <>
      <PageActions>
        {canManage && (
          <Button variant="primary" icon="save" disabled={saving} onClick={handleSave}>
            {saving ? 'Enregistrement…' : 'Enregistrer les accès KDE'}
          </Button>
        )}
      </PageActions>

      <div className="kde-settings-shell">
        <Card className="kde-sidebar-card" title="Configuration du système" subtitle="Zones KDE Plasma">
          <input
            className="input"
            placeholder="Rechercher un paramètre KDE…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <div className="kde-cat-list">
            {KDE_CATEGORIES.map((cat) => {
              const isActive = !search.trim() && cat.id === activeCatId
              const lockedEleveCount = cat.modules.filter((m) => !getRoleFlag(m.id, 'eleve')).length
              return (
                <button
                  key={cat.id}
                  type="button"
                  className={`kde-cat-btn ${isActive ? 'active' : ''}`}
                  onClick={() => {
                    setSearch('')
                    setActiveCatId(cat.id)
                  }}
                >
                  <span className="kde-cat-left">
                    <Icon name={cat.icon} size={15} />
                    <span>{cat.label}</span>
                  </span>
                  <Badge tone={lockedEleveCount === cat.modules.length ? 'warning' : 'neutral'}>
                    {lockedEleveCount}/{cat.modules.length}
                  </Badge>
                </button>
              )
            })}
          </div>
        </Card>

        <Card
          title={search.trim() ? `Résultats pour « ${search.trim()} »` : activeCategory.label}
          subtitle={search.trim() ? `${displayedModules.length} paramètre(s) trouvé(s)` : activeCategory.desc}
        >
          {!search.trim() && canManage && (
            <div style={{ display: 'flex', gap: 8, marginBottom: 14, flexWrap: 'wrap' }}>
              <Button size="sm" icon="lock" onClick={() => setCategoryPreset(activeCategory, 'staff')}>
                Bloquer toute la zone aux élèves
              </Button>
              <Button size="sm" icon="unlock" onClick={() => setCategoryPreset(activeCategory, 'all')}>
                Autoriser toute la zone à tous
              </Button>
              <Button size="sm" onClick={() => setCategoryPreset(activeCategory, 'none')}>
                Réserver aux Admins uniquement
              </Button>
            </div>
          )}

          <div className="kde-module-list">
            {displayedModules.map((mod) => (
              <div key={mod.id} className="kde-module-row">
                <div className="kde-module-head">
                  <div className="kde-module-title-wrap">
                    <span className="kde-module-icon">
                      <Icon name={mod.icon} size={16} />
                    </span>
                    <div>
                      <div className="kde-module-title">{mod.title}</div>
                      <div className="kde-module-desc">{mod.desc}</div>
                    </div>
                  </div>
                  <Badge tone="neutral">{mod.id}</Badge>
                </div>

                <div className="kde-role-bar">
                  <div className="kde-role-pills">
                    {ROLES.map((role) => {
                      const allowed = getRoleFlag(mod.id, role.id)
                      return (
                        <button
                          key={role.id}
                          type="button"
                          disabled={!canManage}
                          className={`kde-role-pill ${allowed ? 'allowed' : 'blocked'}`}
                          onClick={() => toggleRoleFlag(mod.id, role.id)}
                          title={`${role.label} : ${allowed ? 'Autorisé' : 'Bloqué'}`}
                        >
                          <Icon name={allowed ? 'check' : 'lock'} size={11} />
                          <span>{role.label}</span>
                        </button>
                      )
                    })}
                    <Badge tone="brand">Admin / Suprême : Toujours</Badge>
                  </div>

                  {canManage && (
                    <div className="kde-quick-actions">
                      <Button size="sm" onClick={() => setModulePreset(mod.id, 'none')}>Admins seuls</Button>
                      <Button size="sm" onClick={() => setModulePreset(mod.id, 'staff')}>Staff</Button>
                      <Button size="sm" onClick={() => setModulePreset(mod.id, 'all')}>Tous</Button>
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </>
  )
}
