import React, { useMemo, useState } from 'react'
import { Badge, Button, Card } from '../../../components.jsx'
import { Icon } from '../../../icons.jsx'
import { api } from '../../../api/client.js'

const ROLE_TONES = {
  admin: 'danger',
  direction: 'violet',
  enseignant: 'success',
  viesco: 'warning',
  eleve: 'brand',
}

export default function ClassCard({ item, availableTags = [], users = [], roles = [], canManage, onRefresh, notify }) {
  const [selectedTag, setSelectedTag] = useState('')
  const [selectedUser, setSelectedUser] = useState('')
  const [busy, setBusy] = useState(false)

  const tags = Array.isArray(item.tags) ? item.tags : []
  const members = Array.isArray(item.members) ? item.members : []

  const unattachedTags = useMemo(() => {
    const current = new Set(tags.map((t) => t.toLowerCase()))
    return availableTags.filter((t) => !current.has(t.toLowerCase()))
  }, [availableTags, tags])

  const roleGroups = useMemo(() => {
    const byRole = new Map()
    for (const r of roles) {
      byRole.set(r.id, { id: r.id, name: r.name, members: [] })
    }
    for (const m of members) {
      const rid = m.role || 'eleve'
      if (!byRole.has(rid)) {
        byRole.set(rid, { id: rid, name: m.role_name || rid, members: [] })
      }
      byRole.get(rid).members.push(m)
    }
    return Array.from(byRole.values())
  }, [members, roles])

  const assignableUsers = useMemo(() => {
    const assigned = new Set(members.map((m) => m.username.toLowerCase()))
    return users.filter((u) => !assigned.has((u.username || '').toLowerCase()))
  }, [members, users])

  const saveTags = async (nextTags) => {
    setBusy(true)
    try {
      await api.updateClassTags(item.id, nextTags)
      if (onRefresh) onRefresh()
    } catch (err) {
      notify(err.message || 'Impossible de mettre à jour les étiquettes.', 'danger')
    } finally {
      setBusy(false)
    }
  }

  const handleAttachTag = async () => {
    if (!selectedTag) return
    setSelectedTag('')
    await saveTags([...tags, selectedTag])
  }

  const handleRemoveTag = async (tagToRemove) => {
    await saveTags(tags.filter((t) => t !== tagToRemove))
  }

  const handleAssignMember = async () => {
    if (!selectedUser) return
    setBusy(true)
    try {
      await api.manageClassMember(item.id, selectedUser, 'assign')
      setSelectedUser('')
      if (onRefresh) onRefresh()
      notify('Membre affecté à la classe.', 'success')
    } catch (err) {
      notify(err.message || "Impossible d'affecter ce membre.", 'danger')
    } finally {
      setBusy(false)
    }
  }

  const handleUnassignMember = async (username) => {
    setBusy(true)
    try {
      await api.manageClassMember(item.id, username, 'unassign')
      if (onRefresh) onRefresh()
      notify('Membre retiré de la classe.', 'info')
    } catch (err) {
      notify(err.message || 'Impossible de retirer ce membre.', 'danger')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card
      title={`${item.id} — ${item.name}`}
      subtitle={`${item.level} · salle ${item.room}`}
      actions={<Badge tone="brand">{item.students} élèves</Badge>}
    >
      <div className="class-section">
        <span className="class-label">Étiquettes</span>
        <div className="chips">
          {tags.length === 0 && <span className="class-empty">Aucune étiquette</span>}
          {tags.map((tag) => (
            <span className="chip tag-chip" key={tag}>
              <span>{tag}</span>
              {canManage && (
                <button
                  type="button"
                  className="chip-remove"
                  disabled={busy}
                  onClick={() => handleRemoveTag(tag)}
                  title={`Retirer l'étiquette ${tag}`}
                  aria-label={`Retirer ${tag}`}
                >
                  ×
                </button>
              )}
            </span>
          ))}
        </div>
        {canManage && unattachedTags.length > 0 && (
          <div className="member-assign-row">
            <select
              value={selectedTag}
              onChange={(e) => setSelectedTag(e.target.value)}
              disabled={busy}
            >
              <option value="">Associer une étiquette…</option>
              {unattachedTags.map((t) => (
                <option key={t} value={t}>{t}</option>
              ))}
            </select>
            <Button size="sm" icon="plus" disabled={busy || !selectedTag} onClick={handleAttachTag}>
              Associer
            </Button>
          </div>
        )}
      </div>

      <div className="class-section">
        <span className="class-label">Membres par rôle</span>
        <div className="role-members-list">
          {roleGroups.map((group) => (
            <div className="role-member-row" key={group.id}>
              <span className="role-member-label">{group.name}</span>
              <div className="chips">
                {group.members.length === 0 ? (
                  <span className="class-empty">Aucun</span>
                ) : (
                  group.members.map((member) => (
                    <Badge tone={ROLE_TONES[group.id] || 'neutral'} key={member.username}>
                      <span>{member.display_name || member.username}</span>
                      {canManage && (
                        <button
                          type="button"
                          className="badge-remove"
                          disabled={busy}
                          onClick={() => handleUnassignMember(member.username)}
                          title={`Retirer ${member.username} de la classe`}
                          aria-label={`Retirer ${member.username}`}
                        >
                          ×
                        </button>
                      )}
                    </Badge>
                  ))
                )}
              </div>
            </div>
          ))}
        </div>

        {canManage && assignableUsers.length > 0 && (
          <div className="member-assign-row">
            <select
              value={selectedUser}
              onChange={(e) => setSelectedUser(e.target.value)}
              disabled={busy}
            >
              <option value="">Affecter un utilisateur…</option>
              {assignableUsers.map((u) => (
                <option key={u.username} value={u.username}>
                  {u.display_name || u.username} ({u.username}) — {u.effective_role_name || u.role}
                </option>
              ))}
            </select>
            <Button size="sm" variant="primary" icon="plus" disabled={busy || !selectedUser} onClick={handleAssignMember}>
              Affecter
            </Button>
          </div>
        )}
      </div>

      <div className="share-grid">
        <div><Icon name="folder" size={15} /><span><strong>Dossier Cours</strong><small>Enseignants R/W · élèves lecture</small></span></div>
        <div><Icon name="folder" size={15} /><span><strong>Dépôt devoirs</strong><small>Boîte aux lettres étanche</small></span></div>
      </div>
      <div className="card-footer-actions">
        <Button size="sm" icon="folder" onClick={() => notify(`Partage Samba : \\\\serveur.lyux.lan\\classes\\${item.id}`, 'info')}>Partages Samba</Button>
      </div>
    </Card>
  )
}
