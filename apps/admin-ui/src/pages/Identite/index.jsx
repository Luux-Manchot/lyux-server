import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { Badge, Button, Card, EmptyState, IconButton, Toggle } from '../../components.jsx'
import { Icon } from '../../icons.jsx'
import { api } from '../../api/client.js'
import { ROLE_TONES } from '../Utilisateurs/components/constants.js'
import RoleModal from './components/RoleModal.jsx'
import './Identite.css'

// Statut d'implémentation réel de chaque permission Admin Panel :
// 'yellow' = contrôle partiel (interface uniquement), 'red' = non contrôlé côté serveur.
const PERMISSION_STATUS = {
  'parc.view': { level: 'yellow', reason: "Contrôle partiel (interface uniquement) : l'API ne bloque pas encore la lecture." },
  'apps.view': { level: 'yellow', reason: "Contrôle partiel (interface uniquement) : l'API ne bloque pas encore la lecture." },
  'releases.view': { level: 'yellow', reason: "Contrôle partiel (interface uniquement) : l'API ne bloque pas encore la lecture." },
  'parc.manage': { level: 'red', reason: 'Non contrôlé côté serveur : cette option peut ne pas fonctionner.' },
  'apps.manage': { level: 'red', reason: 'Non contrôlé côté serveur : cette option peut ne pas fonctionner.' },
  'releases.manage': { level: 'red', reason: 'Non contrôlé côté serveur : cette option peut ne pas fonctionner.' },
  'cockpit.access': { level: 'red', reason: 'Non contrôlé côté serveur : cette option peut ne pas fonctionner.' },
}

const ADMIN_PANEL_CATEGORIES = [
  {
    id: 'panel-access',
    title: 'Accès Admin Panel',
    icon: 'dashboard',
    keys: ['dashboard.view'],
  },
  {
    id: 'parc',
    title: 'Parc & Postes',
    icon: 'monitor',
    keys: ['parc.view', 'parc.manage', 'parc.room_lock', 'parc.ssh_exec'],
  },
  {
    id: 'logiciels',
    title: 'Logiciels & Système',
    icon: 'cube',
    keys: ['apps.view', 'apps.manage', 'profiles.view', 'profiles.manage', 'releases.view', 'releases.manage'],
  },
  {
    id: 'users',
    title: 'Utilisateurs & Droits',
    icon: 'users',
    keys: ['users.view', 'users.manage', 'roles.view', 'roles.manage'],
  },
  {
    id: 'admin',
    title: 'Administration & Serveur',
    icon: 'settings',
    keys: ['setup.manage', 'cockpit.access'],
  },
]

const KDE_CATEGORIES = [
  {
    id: 'appearance',
    title: 'Apparence & Bureau',
    icon: 'eye',
    modules: [
      { id: 'kcm_lookandfeel', title: 'Thème global & Style', desc: 'Changer le thème général Plasma.' },
      { id: 'kcm_colors', title: 'Couleurs & Icônes', desc: 'Modifier la palette de couleurs et les icônes.' },
      { id: 'kcm_wallpaper', title: 'Fond d’écran & Activités', desc: 'Changer le fond d’écran et les activités.' },
      { id: 'kcm_panels', title: 'Tableaux de bord & Widgets', desc: 'Modifier les barres des tâches et widgets.' },
    ],
  },
  {
    id: 'security',
    title: 'Sécurité & Confidentialité',
    icon: 'lock',
    modules: [
      { id: 'kcm_screenlocker', title: 'Verrouillage de l’écran', desc: 'Délai et apparence de l’écran de verrouillage.' },
      { id: 'kcm_kwallet', title: 'Portefeuille KDE (KWallet)', desc: 'Stockage local des mots de passe.' },
    ],
  },
  {
    id: 'network',
    title: 'Réseau & Connectivité',
    icon: 'wifi',
    modules: [
      { id: 'kcm_networkmanagement', title: 'Connexions réseau (IP / Wi-Fi / DNS)', desc: 'Configuration Ethernet, Wi-Fi et proxy.' },
      { id: 'kcm_bluetooth', title: 'Bluetooth', desc: 'Activation et appairage Bluetooth.' },
    ],
  },
  {
    id: 'system',
    title: 'Système & Comptes',
    icon: 'settings',
    modules: [
      { id: 'kcm_users', title: 'Utilisateurs & Comptes locaux', desc: 'Gestion des comptes locaux sur le poste.' },
      { id: 'kcm_sddm', title: 'Écran de connexion (SDDM)', desc: 'Configuration du gestionnaire de connexion.' },
      { id: 'kcm_updates', title: 'Mises à jour du système', desc: 'Accès aux mises à jour KDE.' },
      { id: 'kcm_powerdevil', title: 'Gestion de l’énergie', desc: 'Mise en veille et extinction écran.' },
      { id: 'kcm_clock', title: 'Date et heure', desc: 'Fuseau horaire et format de l’horloge.' },
    ],
  },
  {
    id: 'apps',
    title: 'Applications & Terminal',
    icon: 'cube',
    modules: [
      { id: 'action_shell_access', title: 'Accès Terminal / Shell depuis Plasma', desc: 'Lancement de commandes shell depuis KDE.' },
      { id: 'action_discover', title: 'Boutique KDE Discover', desc: 'Accès à Discover hors catalogue LyuX.' },
    ],
  },
]

const PLANNED_CLIENT_PERMISSIONS = [
  { key: 'client.usb', label: 'Accès aux périphériques USB / stockage externe' },
  { key: 'client.print', label: 'Impression locale et réseau' },
  { key: 'client.tty', label: 'Accès au terminal local (TTY)' },
]

const normalizeText = (value) => String(value || '')
  .normalize('NFD')
  .replace(/[\u0300-\u036f]/g, '')
  .toLowerCase()
  .trim()

export default function Identite({ notify, permissions = {}, onFilterUsersByRole }) {
  const [roles, setRoles] = useState([])
  const [matrix, setMatrix] = useState([])
  const [users, setUsers] = useState([])
  const [kdeAccess, setKdeAccess] = useState({})
  const [selectedRoleId, setSelectedRoleId] = useState(null)
  const [roleSearch, setRoleSearch] = useState('')
  const [activeZone, setActiveZone] = useState('admin_panel')
  const [showRoleModal, setShowRoleModal] = useState(false)

  const canManageRoles = permissions['roles.manage'] !== false
  const canManageProfiles = permissions['profiles.manage'] !== false

  const loadData = useCallback(() => {
    api.getRoles()
      .then((res) => {
        if (Array.isArray(res?.roles)) setRoles(res.roles)
        if (Array.isArray(res?.matrix)) setMatrix(res.matrix)
      })
      .catch((err) => {
        notify(err.message || 'Impossible de charger les rôles.', 'danger')
      })

    api.getUsers()
      .then((list) => {
        if (Array.isArray(list)) {
          setUsers(list.map((u, idx) => ({
            id: u.id || `u-${idx}`,
            username: u.username,
            role: u.effective_role || u.role || 'eleve',
            roles: Array.isArray(u.roles) && u.roles.length > 0 ? u.roles : [u.effective_role || u.role || 'eleve'],
          })))
        }
      })
      .catch(() => {})

    api.getDesktopPolicy()
      .then((res) => {
        const acc = res?.desktop_policy?.kde_access
        if (acc && typeof acc === 'object') setKdeAccess(acc)
      })
      .catch(() => {})
  }, [notify])

  useEffect(() => {
    loadData()
  }, [loadData])

  const filteredRoles = useMemo(() => {
    const term = normalizeText(roleSearch)
    if (!term) return roles
    return roles.filter((r) => normalizeText(`${r.name} ${r.id} ${r.description || ''}`).includes(term))
  }, [roles, roleSearch])

  const selectedRole = filteredRoles.find((r) => r.id === selectedRoleId) || filteredRoles[0] || roles[0] || null

  const handleTogglePermission = async (permKey) => {
    if (!selectedRole) return
    if (!canManageRoles) {
      notify('Permission roles.manage requise.', 'warning')
      return
    }
    const previous = matrix
    const updated = matrix.map((row) => (
      row.key === permKey ? { ...row, [selectedRole.id]: !row[selectedRole.id] } : row
    ))
    setMatrix(updated)
    try {
      await api.updatePermissions(updated)
      notify('Permissions enregistrées.', 'success')
    } catch (err) {
      setMatrix(previous)
      notify(err.message || 'Erreur lors de la mise à jour des permissions.', 'danger')
    }
  }

  const handleToggleKde = async (modId) => {
    if (!selectedRole) return
    if (!canManageProfiles) {
      notify('Permission profiles.manage requise.', 'warning')
      return
    }
    const previous = kdeAccess
    const currentEntry = kdeAccess[modId] || {}
    const next = {
      ...kdeAccess,
      [modId]: {
        ...currentEntry,
        [selectedRole.id]: !currentEntry[selectedRole.id],
      },
    }
    setKdeAccess(next)
    try {
      await api.saveDesktopPolicy({ kde_access: next })
      notify('Paramètre KDE enregistré.', 'success')
    } catch (err) {
      setKdeAccess(previous)
      notify(err.message || 'Erreur lors de la sauvegarde KDE.', 'danger')
    }
  }

  const handleDeleteRole = async (role) => {
    if (!canManageRoles || role.system) return
    try {
      await api.deleteRole(role.id)
      notify(`Rôle « ${role.name} » supprimé.`, 'info')
      if (selectedRoleId === role.id) setSelectedRoleId(null)
      loadData()
    } catch (err) {
      notify(err.message || 'Impossible de supprimer ce rôle.', 'danger')
    }
  }

  const adminPanelGroups = useMemo(() => {
    const byKey = new Map(matrix.map((row) => [row.key || row.feature, row]))
    return ADMIN_PANEL_CATEGORIES.map((cat) => ({
      ...cat,
      rows: cat.keys.map((k) => byKey.get(k)).filter(Boolean),
    })).filter((cat) => cat.rows.length > 0)
  }, [matrix])

  const sessionMultiRow = useMemo(
    () => matrix.find((r) => r.key === 'sessions.multi') || null,
    [matrix]
  )

  return (
    <>
      <div className="identite-split">
        <Card
          title="Rôles"
          subtitle={`${filteredRoles.length} affiché(s)`}
          actions={canManageRoles && (
            <Button variant="primary" size="sm" icon="plus" onClick={() => setShowRoleModal(true)}>
              Ajouter
            </Button>
          )}
        >
          <div className="identite-search-wrap">
            <Icon name="search" size={13} />
            <input
              type="text"
              value={roleSearch}
              onChange={(e) => setRoleSearch(e.target.value)}
              placeholder="Rechercher…"
            />
            {roleSearch && (
              <button type="button" className="identite-search-clear" onClick={() => setRoleSearch('')} aria-label="Effacer">
                ×
              </button>
            )}
          </div>

          <div className="roles-list">
            {filteredRoles.length === 0 ? (
              <EmptyState icon="shield" title="Aucun rôle" description="Aucun rôle trouvé." compact />
            ) : (
              filteredRoles.map((role) => {
                const count = users.filter((u) => u.roles.includes(role.id) || u.role === role.id).length
                return (
                  <div
                    role="button"
                    tabIndex={0}
                    key={role.id}
                    className={`role-list-item ${selectedRole?.id === role.id ? 'selected' : ''}`}
                    onClick={() => setSelectedRoleId(role.id)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault()
                        setSelectedRoleId(role.id)
                      }
                    }}
                  >
                    <div className="role-list-meta">
                      <strong>{role.name}</strong>
                      <small>{count} utilisateur{count > 1 ? 's' : ''} · priorité {role.priority ?? 50}</small>
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                      <Badge tone={ROLE_TONES[role.id] || 'neutral'} dot>
                        {role.system ? 'Système' : 'Perso'}
                      </Badge>
                      {onFilterUsersByRole && (
                        <IconButton
                          icon="search"
                          label={`Voir les utilisateurs avec le rôle ${role.name}`}
                          onClick={(e) => {
                            e.stopPropagation()
                            onFilterUsersByRole(role.id)
                          }}
                        />
                      )}
                    </div>
                  </div>
                )
              })
            )}
          </div>
        </Card>

        <Card
          title={selectedRole ? undefined : 'Rôle'}
          subtitle={selectedRole ? undefined : 'Sélectionnez un rôle'}
        >
          {!selectedRole ? (
            <EmptyState icon="shield" title="Aucun rôle sélectionné" description="Choisissez un rôle dans la liste de gauche." compact />
          ) : (
            <div className="identite-detail">
              <div className="identite-detail-head">
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                    <h4>{selectedRole.name}</h4>
                    <Badge tone={ROLE_TONES[selectedRole.id] || 'neutral'} dot>
                      {selectedRole.system ? 'Système' : 'Personnalisé'}
                    </Badge>
                    <Badge tone="neutral">Priorité {selectedRole.priority ?? 50}</Badge>
                  </div>
                  <small>{selectedRole.description || selectedRole.id}</small>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  {onFilterUsersByRole && (
                    <Button size="sm" icon="search" onClick={() => onFilterUsersByRole(selectedRole.id)}>
                      Utilisateurs
                    </Button>
                  )}
                  {canManageRoles && !selectedRole.system && (
                    <IconButton
                      icon="trash"
                      tone="danger"
                      title={`Supprimer le rôle ${selectedRole.name}`}
                      onClick={() => handleDeleteRole(selectedRole)}
                    />
                  )}
                </div>
              </div>

              <div className="identite-tabs" role="tablist">
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeZone === 'admin_panel'}
                  className={`identite-tab ${activeZone === 'admin_panel' ? 'active' : ''}`}
                  onClick={() => setActiveZone('admin_panel')}
                >
                  <Icon name="shield" size={13} />
                  <span>Admin Panel</span>
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeZone === 'kde'}
                  className={`identite-tab ${activeZone === 'kde' ? 'active' : ''}`}
                  onClick={() => setActiveZone('kde')}
                >
                  <Icon name="sliders" size={13} />
                  <span>Paramètres KDE</span>
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeZone === 'client'}
                  className={`identite-tab ${activeZone === 'client' ? 'active' : ''}`}
                  onClick={() => setActiveZone('client')}
                >
                  <Icon name="monitor" size={13} />
                  <span>Poste client & Sessions</span>
                </button>
              </div>

              {activeZone === 'admin_panel' && (
                <div className="identite-permissions">
                  {adminPanelGroups.map((cat) => (
                    <section className="detail-section" key={cat.id}>
                      <h5 className="detail-section-title">
                        <Icon name={cat.icon} size={13} />
                        {cat.title}
                      </h5>
                      {cat.rows.map((row) => {
                        const allowed = Boolean(row[selectedRole.id])
                        const permId = row.key || row.feature
                        const statusInfo = PERMISSION_STATUS[permId]
                        return (
                          <div className="info-row" key={permId}>
                            <span className="identite-perm-label">
                              <span>{permId === 'dashboard.view' ? "Accès à l'Admin Panel (Tableau de bord)" : row.feature}</span>
                              {statusInfo && (
                                <span
                                  className={`identite-perm-warn ${statusInfo.level}`}
                                  title={statusInfo.reason}
                                  aria-label={statusInfo.reason}
                                >
                                  <Icon name="alert" size={13} />
                                </span>
                              )}
                            </span>
                            <span className="identite-perm-switch">
                              <span className="muted" style={{ fontSize: 11.5 }}>
                                {allowed ? 'Autorisé' : 'Refusé'}
                              </span>
                              <Toggle
                                checked={allowed}
                                disabled={!canManageRoles}
                                onChange={() => handleTogglePermission(permId)}
                                label={`${row.feature} pour ${selectedRole.name}`}
                              />
                            </span>
                          </div>
                        )
                      })}
                    </section>
                  ))}
                </div>
              )}

              {activeZone === 'kde' && (
                <div className="identite-permissions">
                  {KDE_CATEGORIES.map((cat) => (
                    <section className="detail-section" key={cat.id}>
                      <h5 className="detail-section-title">
                        <Icon name={cat.icon} size={13} />
                        {cat.title}
                      </h5>
                      {cat.modules.map((mod) => {
                        const allowed = Boolean(kdeAccess[mod.id]?.[selectedRole.id])
                        return (
                          <div className="info-row" key={mod.id}>
                            <span className="identite-perm-label">
                              <span>{mod.title}</span>
                              <span
                                className="identite-perm-warn yellow"
                                title="Appliqué côté poste client KDE (selon synchronisation de session)."
                                aria-label="Appliqué côté poste client KDE"
                              >
                                <Icon name="alert" size={13} />
                              </span>
                            </span>
                            <span className="identite-perm-switch">
                              <span className="muted" style={{ fontSize: 11.5 }}>
                                {allowed ? 'Autorisé' : 'Bloqué'}
                              </span>
                              <Toggle
                                checked={allowed}
                                disabled={!canManageProfiles}
                                onChange={() => handleToggleKde(mod.id)}
                                label={`${mod.title} pour ${selectedRole.name}`}
                              />
                            </span>
                          </div>
                        )
                      })}
                    </section>
                  ))}
                </div>
              )}

              {activeZone === 'client' && (
                <div className="identite-permissions">
                  <section className="detail-section">
                    <h5 className="detail-section-title">
                      <Icon name="activity" size={13} />
                      Sessions
                    </h5>
                    {sessionMultiRow && (
                      <div className="info-row">
                        <span className="identite-perm-label">
                          <span>{sessionMultiRow.feature}</span>
                        </span>
                        <span className="identite-perm-switch">
                          <span className="muted" style={{ fontSize: 11.5 }}>
                            {sessionMultiRow[selectedRole.id] ? 'Autorisé' : 'Refusé'}
                          </span>
                          <Toggle
                            checked={Boolean(sessionMultiRow[selectedRole.id])}
                            disabled={!canManageRoles}
                            onChange={() => handleTogglePermission('sessions.multi')}
                            label={`${sessionMultiRow.feature} pour ${selectedRole.name}`}
                          />
                        </span>
                      </div>
                    )}
                  </section>

                  <section className="detail-section">
                    <h5 className="detail-section-title">
                      <Icon name="monitor" size={13} />
                      Restrictions poste client (à venir)
                    </h5>
                    {PLANNED_CLIENT_PERMISSIONS.map((item) => (
                      <div className="info-row" key={item.key}>
                        <span className="identite-perm-label">
                          <span>{item.label}</span>
                          <span
                            className="identite-perm-warn red"
                            title="Non encore implémenté côté poste client : cette option ne fonctionne pas encore."
                            aria-label="Non encore implémenté côté poste client"
                          >
                            <Icon name="alert" size={13} />
                          </span>
                        </span>
                        <span className="identite-perm-switch">
                          <span className="muted" style={{ fontSize: 11.5 }}>Bientôt</span>
                          <Toggle checked={false} disabled onChange={() => {}} label={item.label} />
                        </span>
                      </div>
                    ))}
                  </section>
                </div>
              )}
            </div>
          )}
        </Card>
      </div>

      <RoleModal
        open={showRoleModal}
        onClose={() => setShowRoleModal(false)}
        onCreated={loadData}
        notify={notify}
      />
    </>
  )
}
