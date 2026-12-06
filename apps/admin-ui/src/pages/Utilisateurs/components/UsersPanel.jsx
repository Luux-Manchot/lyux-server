import React, { useEffect, useMemo, useState } from 'react'
import { Avatar, Badge, Button, Card, IconButton, Modal, Select, Toolbar } from '../../../components.jsx'
import { Icon } from '../../../icons.jsx'
import { api } from '../../../api/client.js'
import { ROLE_LABELS, ROLE_TONES } from './constants.js'

function generateRandomPassword(length = 14) {
  const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#%'
  let out = ''
  for (let i = 0; i < length; i += 1) {
    out += chars[Math.floor(Math.random() * chars.length)]
  }
  return out
}

// `display_name` est stocké « Prénom NOM » : on le découpe au premier espace
// le temps que l'API n'expose pas `first_name` / `last_name` (issue #38).
function splitDisplayName(displayName) {
  const value = (displayName || '').trim()
  const idx = value.indexOf(' ')
  if (idx === -1) return { first: value, last: '' }
  return { first: value.slice(0, idx), last: value.slice(idx + 1).trim() }
}

function formatDateTime(iso) {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
}

function formatDuration(startIso, endIso) {
  const start = new Date(startIso)
  const end = endIso ? new Date(endIso) : new Date()
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return '—'
  const minutes = Math.max(0, Math.round((end.getTime() - start.getTime()) / 60000))
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  if (hours === 0) return `${rest} min`
  return `${hours} h ${String(rest).padStart(2, '0')} min`
}

// Une ligne de fiche : libellé à gauche, valeur à droite, petit crayon si modifiable.
function InfoRow({ label, value, mono = false, placeholder = '—', disabled = false, editable = false, onSave }) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(value || '')

  useEffect(() => {
    setDraft(value || '')
    setEditing(false)
  }, [value])

  if (!editable) {
    return (
      <div className="info-row">
        <span className="info-label">{label}</span>
        <span className={`info-value ${mono ? 'mono' : ''} ${value ? '' : 'is-empty'}`}>{value || placeholder}</span>
      </div>
    )
  }

  if (!editing) {
    return (
      <div className="info-row">
        <span className="info-label">{label}</span>
        <span className={`info-value ${mono ? 'mono' : ''} ${value ? '' : 'is-empty'}`}>{value || placeholder}</span>
        {!disabled && (
          <IconButton icon="pencil" label={`Modifier : ${label}`} onClick={() => setEditing(true)} />
        )}
      </div>
    )
  }

  const commit = () => {
    setEditing(false)
    if ((draft || '').trim() === (value || '')) return
    onSave((draft || '').trim())
  }

  return (
    <div className="info-row is-editing">
      <span className="info-label">{label}</span>
      <span className="info-edit">
        <input
          autoFocus
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault()
              commit()
            }
            if (event.key === 'Escape') {
              setDraft(value || '')
              setEditing(false)
            }
          }}
        />
        <IconButton icon="check" label="Valider" onClick={commit} />
        <IconButton icon="close" label="Annuler" onClick={() => { setDraft(value || ''); setEditing(false) }} />
      </span>
    </div>
  )
}

// Panneau glissant multi-sélection : un compte peut porter plusieurs rôles.
function RolePicker({ options, selectedRoles, labelFor, disabled = false, onChange }) {
  const [open, setOpen] = useState(false)

  return (
    <div className="info-row role-row">
      <span className="info-label">Rôle(s)</span>
      <span className="role-picker">
        <button
          type="button"
          className="role-picker-toggle"
          disabled={disabled}
          aria-expanded={open}
          onClick={() => setOpen((value) => !value)}
        >
          <span className="role-picker-chips">
            {selectedRoles.length === 0 ? (
              <span className="info-value is-empty">Aucun rôle</span>
            ) : (
              selectedRoles.map((role) => (
                <Badge key={role} tone={ROLE_TONES[role] || 'neutral'} dot>{labelFor(role)}</Badge>
              ))
            )}
          </span>
          <Icon name={open ? 'chevronUp' : 'chevronDown'} size={11} />
        </button>

        {open && (
          <>
            <div className="picker-backdrop" onClick={() => setOpen(false)} />
            <div className="role-picker-panel" role="group" aria-label="Rôles attribuables">
              {options.map((option) => {
                const checked = selectedRoles.includes(option.value)
                return (
                  <label key={option.value} className={`role-picker-option ${checked ? 'checked' : ''}`}>
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => onChange(option.value)}
                    />
                    <Badge tone={ROLE_TONES[option.value] || 'neutral'} dot>{option.label}</Badge>
                  </label>
                )
              })}
              <p className="role-picker-hint">Le rôle le plus prioritaire s’applique.</p>
            </div>
          </>
        )}
      </span>
    </div>
  )
}

export default function UsersPanel({
  notify,
  search,
  onSearch,
  roleFilter,
  onRoleFilterChange,
  tagFilter = 'all',
  onTagFilterChange,
  sortBy = 'name-asc',
  onSortByChange,
  groupBy = 'none',
  onGroupByChange,
  rows,
  allUsers = [],
  tags = [],
  machines = [],
  canManage = true,
  onUserUpdated,
  onAddUser,
  onImportCsv,
  onManageTags,
  oneTimeSecret = null,
  onClearOneTimeSecret,
}) {
  const [selectedUsername, setSelectedUsername] = useState(null)

  useEffect(() => {
    if (oneTimeSecret?.username) {
      setSelectedUsername(oneTimeSecret.username)
    }
  }, [oneTimeSecret])
  const [roleCatalog, setRoleCatalog] = useState([])
  const [newGroup, setNewGroup] = useState('')
  const [uid, setUid] = useState(null)

  const [pwdOpen, setPwdOpen] = useState(false)
  const [pwdValue, setPwdValue] = useState('')
  const [historyOpen, setHistoryOpen] = useState(false)
  const [sessions, setSessions] = useState(null)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [deleteConfirm, setDeleteConfirm] = useState('')
  const [disableOpen, setDisableOpen] = useState(false)
  const [disableMode, setDisableMode] = useState('now')
  const [disableUntil, setDisableUntil] = useState('')
  const [saving, setSaving] = useState(false)

  const selected = rows.find((u) => u.username === selectedUsername) || rows[0] || null
  const selectedName = selected?.username

  // Catalogue de rôles : la vue Utilisateurs reste utilisable sans `roles.view`.
  useEffect(() => {
    api.getRoles()
      .then((res) => {
        const list = Array.isArray(res?.roles) ? res.roles : []
        if (list.length > 0) setRoleCatalog(list.map((r) => ({ value: r.id, label: r.name || r.id })))
      })
      .catch(() => {})
  }, [])

  // UID : même règle que `sessions.stable_uid_for_username` (sha256 → 10000 + n % 50000).
  // Calcul local en attendant que l'API l'expose (issue #38).
  useEffect(() => {
    let cancelled = false
    setUid(null)
    const name = selectedName
    if (!name || !window.crypto?.subtle || !window.TextEncoder) return undefined
    window.crypto.subtle.digest('SHA-256', new TextEncoder().encode(name.trim().toLowerCase()))
      .then((buffer) => {
        if (cancelled) return
        setUid(10000 + (new DataView(buffer).getUint32(0) % 50000))
      })
      .catch(() => {})
    return () => { cancelled = true }
  }, [selectedName])

  useEffect(() => {
    setNewGroup('')
    setDeleteConfirm('')
    setDisableMode('now')
    setDisableUntil('')
  }, [selectedName])

  const lastMachine = selected
    ? machines.find((m) => (m.user || '').toLowerCase() === selected.username.toLowerCase())
    : null

  const groups = selected && Array.isArray(selected.groups) ? selected.groups : []

  const roleOptions = roleCatalog.length > 0
    ? roleCatalog
    : Object.entries(ROLE_LABELS).map(([value, label]) => ({ value, label }))
  const roleLabel = (roleId) => {
    const found = roleOptions.find((r) => r.value === roleId)
    return found ? found.label : (ROLE_LABELS[roleId] || roleId)
  }

  const rolesOf = (user) => (
    Array.isArray(user?.roles) && user.roles.length > 0 ? user.roles : [user?.role || 'eleve']
  )

  const { first: currentFirst, last: currentLast } = splitDisplayName(selected?.displayName)

  const run = async (action, successMessage) => {
    setSaving(true)
    try {
      await action()
      if (successMessage) notify(successMessage, 'success')
      if (onUserUpdated) onUserUpdated()
      return true
    } catch (err) {
      notify(err.message || 'Erreur lors de la mise à jour.', 'danger')
      return false
    } finally {
      setSaving(false)
    }
  }

  const saveDisplayPart = (part, value) => {
    if (!selected) return Promise.resolve()
    const display = part === 'first'
      ? `${value} ${currentLast}`.trim()
      : `${currentFirst} ${value}`.trim()
    return run(
      () => api.updateUser(selected.username, { display_name: display }),
      `Identité de ${selected.username} mise à jour.`
    )
  }

  const saveClasse = (value) => run(
    () => api.updateUser(selected.username, { classe: value }),
    `Classe / service de ${selected.username} mis à jour.`
  )

  const toggleRole = (roleId) => {
    if (!selected) return
    const current = rolesOf(selected)
    const next = current.includes(roleId)
      ? current.filter((r) => r !== roleId)
      : [...current, roleId]
    const safeNext = next.length > 0 ? next : current
    run(() => api.updateUser(selected.username, { roles: safeNext }), `Rôles de ${selected.username} mis à jour.`)
  }

  const handleAddGroup = () => {
    const group = newGroup.trim()
    if (!selected || !group) return
    if (groups.includes(group)) {
      notify('Ce groupe est déjà attribué.', 'warning')
      return
    }
    setNewGroup('')
    run(
      () => api.updateUser(selected.username, { groups: [...groups, group] }),
      `Groupe « ${group} » ajouté à ${selected.username}.`
    )
  }

  const handleRemoveGroup = (groupName) => {
    if (!selected) return
    run(
      () => api.updateUser(selected.username, { groups: groups.filter((g) => g !== groupName) }),
      `Groupe « ${groupName} » retiré.`
    )
  }

  const openPasswordModal = () => {
    setPwdValue(generateRandomPassword())
    setPwdOpen(true)
  }

  const applyPassword = () => {
    if (!selected || pwdValue.trim().length < 8) {
      notify('Générez un mot de passe d’au moins 8 caractères.', 'warning')
      return
    }
    run(() => api.resetPassword(selected.username, pwdValue.trim()), `Mot de passe de ${selected.username} mis à jour.`)
      .then((ok) => { if (ok) setPwdOpen(false) })
  }

  const openHistoryModal = () => {
    setSessions(null)
    setHistoryOpen(true)
    api.getSessions()
      .then((data) => setSessions(data || {}))
      .catch((err) => setSessions({ error: err.message }))
  }

  const openDeleteModal = () => {
    setDeleteConfirm('')
    setDeleteOpen(true)
  }

  const confirmDelete = () => {
    if (!selected || deleteConfirm.trim().toLowerCase() !== selected.username.toLowerCase()) return
    setSaving(true)
    api.deleteUser(selected.username)
      .then(() => {
        notify(`Compte ${selected.username} supprimé.`, 'info')
        setDeleteOpen(false)
        setSelectedUsername(null)
        if (onUserUpdated) onUserUpdated()
      })
      .catch((err) => notify(err.message || 'Impossible de supprimer ce compte.', 'danger'))
      .finally(() => setSaving(false))
  }

  const openDisableModal = () => {
    setDisableMode(selected?.status === 'disabled' ? 'activate' : 'now')
    setDisableUntil('')
    setDisableOpen(true)
  }

  const confirmDisable = () => {
    if (!selected) return
    if (disableMode === 'at') {
      setDisableOpen(false)
      notify('Désactivation planifiée indisponible : l’API ne gère pas encore l’échéance (issue #37). Rien n’a été modifié.', 'warning')
      return
    }
    const nextStatus = disableMode === 'activate' ? 'active' : 'disabled'
    setSaving(true)
    api.updateUser(selected.username, { status: nextStatus })
      .then(() => {
        notify(`Compte ${selected.username} ${nextStatus === 'active' ? 'réactivé' : 'désactivé'}.`, 'info')
        setDisableOpen(false)
        if (onUserUpdated) onUserUpdated()
      })
      .catch((err) => notify(err.message || 'Erreur lors du changement de statut.', 'danger'))
      .finally(() => setSaving(false))
  }

  const activeSessions = sessions && !sessions.error && selected
    ? (sessions.active_sessions?.[selected.username] || [])
    : []
  const sessionSync = sessions && !sessions.error && selected
    ? (sessions.session_sync?.[selected.username] || null)
    : null
  const isDisabled = selected?.status === 'disabled'
  const isSupreme = Boolean(selected?.is_supreme)

  const tagOptions = useMemo(() => {
    const set = new Set()
    for (const t of tags) if (t.name) set.add(t.name)
    for (const u of allUsers) {
      for (const g of u.groups || []) if (g) set.add(g)
    }
    return Array.from(set).sort((a, b) => a.localeCompare(b, 'fr'))
  }, [tags, allUsers])

  const hasActiveFilters = Boolean(
    search.trim() ||
    roleFilter !== 'all' ||
    tagFilter !== 'all' ||
    sortBy !== 'name-asc' ||
    groupBy !== 'none'
  )

  const resetFilters = () => {
    onSearch?.('')
    onRoleFilterChange?.('all')
    onTagFilterChange?.('all')
    onSortByChange?.('name-asc')
    onGroupByChange?.('none')
  }

  const groupedRows = useMemo(() => {
    if (groupBy === 'none') return [{ key: 'all', label: null, items: rows }]
    const groupsMap = new Map()
    const pushTo = (key, label, user) => {
      if (!groupsMap.has(key)) groupsMap.set(key, { key, label, items: [] })
      groupsMap.get(key).items.push(user)
    }
    for (const user of rows) {
      if (groupBy === 'role') {
        const lbl = user.roleName || roleLabel(user.role)
        pushTo(user.role, lbl, user)
      } else if (groupBy === 'tag') {
        if (!user.groups || user.groups.length === 0) {
          pushTo('__none__', 'Sans tag', user)
        } else {
          for (const g of user.groups) pushTo(g.toLowerCase(), g, user)
        }
      }
    }
    return Array.from(groupsMap.values()).sort((a, b) => (a.label || '').localeCompare(b.label || '', 'fr'))
  }, [rows, groupBy])

  const renderUserItem = (user) => {
    const subParts = [user.username]
    if (Array.isArray(user.groups) && user.groups.length > 0) {
      subParts.push(user.groups.join(', '))
    }
    return (
      <button
        type="button"
        key={user.id || user.username}
        className={`user-list-item ${selected?.username === user.username ? 'selected' : ''}`}
        onClick={() => setSelectedUsername(user.username)}
      >
        <div className="user-list-meta">
          <strong>{user.displayName || user.username}</strong>
          <small className="mono">{subParts.join(' · ')}</small>
        </div>
        <Badge tone={ROLE_TONES[user.role] || 'neutral'}>
          {user.roleName || roleLabel(user.role)}
        </Badge>
      </button>
    )
  }

  return (
    <>
      <div className="users-split">
        <Card
          title="Comptes"
          subtitle={`${rows.length} affiché(s)`}
          actions={(onAddUser || onImportCsv) && (
            <div style={{ display: 'flex', gap: '8px' }}>
              {onManageTags && (
                <Button size="sm" icon="layers" onClick={onManageTags}>
                  Tags
                </Button>
              )}
              {onImportCsv && (
                <Button size="sm" icon="file" onClick={onImportCsv}>
                  Importer CSV
                </Button>
              )}
              {onAddUser && (
                <Button variant="primary" size="sm" icon="plus" onClick={onAddUser}>
                  Ajouter
                </Button>
              )}
            </div>
          )}
        >
          <div className="users-filters-bar">
            <div className="users-search-row">
              <div className="users-search-input-wrap">
                <Icon name="search" size={13} />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => onSearch(e.target.value)}
                  placeholder="Rechercher…"
                />
                {search && (
                  <button
                    type="button"
                    className="users-search-clear"
                    onClick={() => onSearch('')}
                    aria-label="Effacer la recherche"
                  >
                    ×
                  </button>
                )}
              </div>
              {hasActiveFilters && (
                <Button size="sm" onClick={resetFilters} title="Réinitialiser les filtres">
                  Réinit.
                </Button>
              )}
            </div>

            <div className="users-filters-grid">
              <select value={roleFilter} onChange={(e) => onRoleFilterChange(e.target.value)} aria-label="Filtrer par rôle">
                <option value="all">Tous les rôles</option>
                {roleOptions.map((r) => (
                  <option key={r.value} value={r.value}>{r.label}</option>
                ))}
              </select>

              <select value={tagFilter} onChange={(e) => onTagFilterChange?.(e.target.value)} aria-label="Filtrer par tag">
                <option value="all">Tous les tags</option>
                <option value="__none__">Sans tag</option>
                {tagOptions.map((t) => (
                  <option key={t} value={t}>{t}</option>
                ))}
              </select>

              <select value={sortBy} onChange={(e) => onSortByChange?.(e.target.value)} aria-label="Trier les comptes">
                <option value="name-asc">Tri : Nom (A → Z)</option>
                <option value="name-desc">Tri : Nom (Z → A)</option>
                <option value="username-asc">Tri : Identifiant</option>
                <option value="role">Tri : Rôle</option>
              </select>

              <select value={groupBy} onChange={(e) => onGroupByChange?.(e.target.value)} aria-label="Classifier par">
                <option value="none">Vue : Liste simple</option>
                <option value="role">Classer : Par rôle</option>
                <option value="tag">Classer : Par tag</option>
              </select>
            </div>
          </div>

          <div className="users-list">
            {rows.length === 0 ? (
              <p className="muted" style={{ margin: '8px 0' }}>Aucun compte trouvé.</p>
            ) : (
              groupedRows.map((grp) => (
                <React.Fragment key={grp.key}>
                  {grp.label && (
                    <div className="users-group-header">
                      <span>{grp.label}</span>
                      <span>{grp.items.length}</span>
                    </div>
                  )}
                  {grp.items.map(renderUserItem)}
                </React.Fragment>
              ))
            )}
          </div>
        </Card>

        <Card
          title={selected ? selected.displayName : 'Fiche compte'}
          subtitle={selected ? selected.username : 'Sélectionnez un compte'}
        >
          {!selected ? (
            <p className="muted">Sélectionnez un utilisateur dans la liste de gauche.</p>
          ) : (
            <>
              <div className="user-detail-head">
                <div className="user-detail-identity">
                  <Avatar name={selected.displayName} tone={ROLE_TONES[selected.role] || 'brand'} />
                  <div>
                    <h4>{selected.displayName}</h4>
                    <small className="mono">{selected.username}</small>
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                  {isSupreme && <Badge tone="brand">Administrateur Suprême</Badge>}
                  <Badge tone={isDisabled ? 'neutral' : 'success'} dot>
                    {isDisabled ? 'Désactivé' : 'Actif'}
                  </Badge>
                </div>
              </div>

              <section className="detail-section">
                <h5 className="detail-section-title">
                  <Icon name="users" size={13} />
                  Informations du compte
                </h5>

                <InfoRow
                  label="Nom"
                  value={currentLast}
                  editable={!isDisabled}
                  disabled={!canManage}
                  onSave={(value) => saveDisplayPart('last', value)}
                />
                <InfoRow
                  label="Prénom"
                  value={currentFirst}
                  editable={!isDisabled}
                  disabled={!canManage}
                  onSave={(value) => saveDisplayPart('first', value)}
                />
                <InfoRow
                  label="Identifiant"
                  value={selected.username}
                  mono
                />
                <InfoRow
                  label="UID"
                  value={uid === null ? '' : String(uid)}
                  mono
                  placeholder="…"
                />
                <RolePicker
                  options={roleOptions}
                  selectedRoles={rolesOf(selected)}
                  labelFor={roleLabel}
                  disabled={!canManage || isSupreme}
                  onChange={toggleRole}
                />
                <InfoRow label="Application par défaut" value={selected.app || ''} placeholder="Standard" />

                <div className="detail-block">
                  <div className="detail-block-head">
                    <span className="info-label" style={{ marginBottom: 0 }}>Tags</span>
                    {onManageTags && (
                      <Button size="sm" icon="layers" onClick={onManageTags}>
                        Gérer les tags
                      </Button>
                    )}
                  </div>
                  <div className="group-chips" style={{ marginBottom: 8 }}>
                    {groups.length === 0 ? (
                      <span className="muted" style={{ fontSize: 11.5 }}>Aucun tag attribué</span>
                    ) : (
                      groups.map((group) => (
                        <span className="group-chip" key={group}>
                          {group}
                          {canManage && (
                            <button type="button" onClick={() => handleRemoveGroup(group)} title="Retirer ce tag">
                              <Icon name="close" size={11} />
                            </button>
                          )}
                        </span>
                      ))
                    )}
                  </div>
                  {canManage && (
                    <div className="user-inline-form">
                      {tagOptions.filter((t) => !groups.includes(t)).length > 0 && (
                        <select
                          value=""
                          onChange={(event) => {
                            const chosen = event.target.value
                            if (chosen) {
                              run(
                                () => api.updateUser(selected.username, { groups: [...groups, chosen] }),
                                `Tag « ${chosen} » ajouté à ${selected.username}.`
                              )
                            }
                          }}
                        >
                          <option value="">Choisir un tag existant…</option>
                          {tagOptions.filter((t) => !groups.includes(t)).map((t) => (
                            <option key={t} value={t}>{t}</option>
                          ))}
                        </select>
                      )}
                      <input
                        value={newGroup}
                        onChange={(event) => setNewGroup(event.target.value)}
                        placeholder="Ajouter un tag…"
                        onKeyDown={(event) => { if (event.key === 'Enter') { event.preventDefault(); handleAddGroup() } }}
                      />
                      <Button size="sm" icon="plus" onClick={handleAddGroup}>Ajouter</Button>
                    </div>
                  )}
                </div>
              </section>

              <section className="detail-section">
                <h5 className="detail-section-title">
                  <Icon name="lock" size={13} />
                  Mots de passe et sécurité
                </h5>

                <div className="info-row">
                  <span className="info-label">Mot de passe</span>
                  <span className="info-value mono dots">••••••••</span>
                  <Button size="sm" icon="pencil" disabled={!canManage || saving} onClick={openPasswordModal}>
                    Modifier
                  </Button>
                </div>

                {oneTimeSecret && oneTimeSecret.username === selected.username && (
                  <div className="pwd-box" role="status">
                    <code>{oneTimeSecret.password}</code>
                    <IconButton
                      icon="file"
                      label="Copier le mot de passe initial"
                      onClick={() => {
                        navigator.clipboard?.writeText(oneTimeSecret.password)
                          .then(() => notify('Mot de passe initial copié.', 'success'))
                          .catch(() => notify('Copie impossible : sélectionnez le mot de passe manuellement.', 'warning'))
                      }}
                    />
                    <Button size="sm" onClick={() => onClearOneTimeSecret?.()}>
                      Masquer
                    </Button>
                  </div>
                )}

                <InfoRow
                  label="Dernier PC utilisé"
                  mono={Boolean(lastMachine)}
                  value={lastMachine
                    ? `${lastMachine.hostname} (${lastMachine.ip})`
                    : (selected.room && selected.room !== 'ALL' ? `Salle ${selected.room}` : '')}
                  placeholder="Aucun poste actif relevé"
                />

                <div className="info-row">
                  <span className="info-label">Historique de connexions</span>
                  <span className="info-value">
                    {activeSessions.length > 0
                      ? `${activeSessions.length} session(s) active(s)`
                      : 'Consulter les sessions'}
                  </span>
                  <Button size="sm" icon="clock" onClick={openHistoryModal}>Ouvrir</Button>
                </div>
              </section>

              <section className="detail-section detail-section-danger">
                <h5 className="detail-section-title">
                  <Icon name="alert" size={13} />
                  Suppression du compte
                </h5>
                <p className="detail-section-note">
                  {isSupreme
                    ? 'Ce compte est le compte Administrateur Suprême fondateur : il est protégé et ne peut être ni supprimé, ni désactivé, ni rétrogradé.'
                    : <>La suppression est définitive : comptes, groupes et affectations de <strong>{selected.username}</strong> sont retirés.</>}
                </p>
                <div className="detail-actions">
                  <Button
                    variant="danger"
                    icon="trash"
                    disabled={!canManage || saving || isSupreme}
                    onClick={openDeleteModal}
                  >
                    Supprimer le compte
                  </Button>
                  <Button
                    icon="power"
                    disabled={!canManage || saving || isSupreme}
                    onClick={openDisableModal}
                  >
                    {isDisabled ? 'Réactiver le compte' : 'Désactiver le compte'}
                  </Button>
                </div>
              </section>
            </>
          )}
        </Card>
      </div>

      <Modal
        open={pwdOpen}
        title="Nouveau mot de passe"
        subtitle={selected ? `Compte ${selected.username}` : ''}
        onClose={() => setPwdOpen(false)}
        footer={
          <>
            <Button onClick={() => setPwdOpen(false)}>Annuler</Button>
            <Button variant="primary" icon="key" disabled={saving} onClick={applyPassword}>
              Appliquer
            </Button>
          </>
        }
      >
        <p className="modal-note">
          Le mot de passe actuel n’est jamais affiché : un mot de passe aléatoire est généré,
          à transmettre à l’utilisateur. Les comptes auront un mot de passe aléatoire par défaut
          et un changement imposé au premier démarrage (issue #35).
        </p>
        <div className="pwd-box">
          <code>{pwdValue}</code>
          <IconButton icon="refresh" label="Régénérer" onClick={() => setPwdValue(generateRandomPassword())} />
          <IconButton
            icon="file"
            label="Copier"
            onClick={() => {
              navigator.clipboard?.writeText(pwdValue)
                .then(() => notify('Mot de passe copié dans le presse-papiers.', 'success'))
                .catch(() => notify('Copie impossible : sélectionnez le mot de passe manuellement.', 'warning'))
            }}
          />
        </div>
      </Modal>

      <Modal
        open={historyOpen}
        title="Historique de connexions"
        subtitle={selected ? `Compte ${selected.username}` : ''}
        onClose={() => setHistoryOpen(false)}
        width="680px"
        footer={<Button variant="primary" onClick={() => setHistoryOpen(false)}>Fermer</Button>}
      >
        {sessions === null && <p className="muted">Chargement des sessions…</p>}

        {sessions?.error && (
          <p className="modal-note">Impossible de charger les sessions : {sessions.error}</p>
        )}

        {sessions && !sessions.error && (
          <>
            {activeSessions.length === 0 ? (
              <p className="muted">Aucune session active actuellement.</p>
            ) : (
              <table className="session-table">
                <thead>
                  <tr>
                    <th>Poste</th>
                    <th>IP</th>
                    <th>Connexion</th>
                    <th>Dernière activité</th>
                    <th>Durée</th>
                  </tr>
                </thead>
                <tbody>
                  {activeSessions.map((session) => (
                    <tr key={`${session.hostname}-${session.started_at}`}>
                      <td className="mono">{session.hostname}</td>
                      <td className="mono">{session.ip || '—'}</td>
                      <td>{formatDateTime(session.started_at)}</td>
                      <td>{formatDateTime(session.last_seen)}</td>
                      <td>
                        {formatDuration(session.started_at, session.last_seen)}
                        <Badge tone="success">en cours</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}

            <div className="session-sync">
              <span className="info-label">Dernière machine synchronisée</span>
              <span className="info-value mono">
                {sessionSync
                  ? `${sessionSync.last_machine || '—'} · ${formatDateTime(sessionSync.last_sync_at)} · ${sessionSync.files_synced ?? 0} fichier(s)`
                  : '—'}
              </span>
            </div>

            <p className="modal-note">
              Seules les sessions en cours sont conservées pour l’instant : l’historique complet
              (postes passés, durée totale, heure de déconnexion) fait l’objet de l’issue #36.
            </p>
          </>
        )}
      </Modal>

      <Modal
        open={deleteOpen}
        title="Supprimer le compte"
        subtitle={selected ? selected.username : ''}
        onClose={() => setDeleteOpen(false)}
        footer={
          <>
            <Button onClick={() => setDeleteOpen(false)}>Annuler</Button>
            <Button
              variant="danger"
              icon="trash"
              disabled={saving || deleteConfirm.trim().toLowerCase() !== (selected?.username || '').toLowerCase()}
              onClick={confirmDelete}
            >
              Supprimer définitivement
            </Button>
          </>
        }
      >
        <p className="modal-note">
          Cette action est irréversible. Tapez l’identifiant du compte pour confirmer.
        </p>
        <label className="form-field">
          <span className="form-label">Identifiant du compte</span>
          <input
            value={deleteConfirm}
            placeholder={selected?.username || ''}
            onChange={(event) => setDeleteConfirm(event.target.value)}
            autoComplete="off"
          />
        </label>
      </Modal>

      <Modal
        open={disableOpen}
        title={isDisabled ? 'Réactiver le compte' : 'Désactiver le compte'}
        subtitle={selected ? selected.username : ''}
        onClose={() => setDisableOpen(false)}
        footer={
          <>
            <Button onClick={() => setDisableOpen(false)}>Annuler</Button>
            <Button variant="primary" icon="check" disabled={saving} onClick={confirmDisable}>
              Confirmer
            </Button>
          </>
        }
      >
        <div className="choice-list">
          {isDisabled ? (
            <label className={`choice ${disableMode === 'activate' ? 'checked' : ''}`}>
              <input
                type="radio"
                name="disable-mode"
                checked={disableMode === 'activate'}
                onChange={() => setDisableMode('activate')}
              />
              <span>
                <strong>Réactiver tout de suite</strong>
                <small>Le compte retrouve immédiatement l’accès.</small>
              </span>
            </label>
          ) : (
            <>
              <label className={`choice ${disableMode === 'now' ? 'checked' : ''}`}>
                <input
                  type="radio"
                  name="disable-mode"
                  checked={disableMode === 'now'}
                  onChange={() => setDisableMode('now')}
                />
                <span>
                  <strong>Désactiver tout de suite</strong>
                  <small>Le compte ne peut plus se connecter immédiatement.</small>
                </span>
              </label>

              <label className={`choice ${disableMode === 'at' ? 'checked' : ''}`}>
                <input
                  type="radio"
                  name="disable-mode"
                  checked={disableMode === 'at'}
                  onChange={() => setDisableMode('at')}
                />
                <span>
                  <strong>
                    Désactiver à une date d’échéance
                    <span className="choice-tag">API à venir · #37</span>
                  </strong>
                  <small>Le compte reste actif jusqu’à la date choisie.</small>
                  <input
                    type="date"
                    className="choice-date"
                    value={disableUntil}
                    disabled={disableMode !== 'at'}
                    onChange={(event) => setDisableUntil(event.target.value)}
                  />
                </span>
              </label>
            </>
          )}
        </div>
      </Modal>
    </>
  )
}
