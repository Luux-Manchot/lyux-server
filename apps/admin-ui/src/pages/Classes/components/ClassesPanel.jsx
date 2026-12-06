import React, { useState } from 'react'
import { Badge, Button, Card, IconButton } from '../../../components.jsx'
import { api } from '../../../api/client.js'

export default function ClassesPanel({ tags = [], users = [], canManage, onRefresh, notify }) {
  const [newTagName, setNewTagName] = useState('')
  const [selectedUserByTag, setSelectedUserByTag] = useState({})
  const [busy, setBusy] = useState(false)

  const handleCreateTag = async (e) => {
    e.preventDefault()
    const clean = newTagName.trim()
    if (!clean) return
    setBusy(true)
    try {
      await api.createTag(clean)
      setNewTagName('')
      if (onRefresh) onRefresh()
      notify(`Tag « ${clean} » créé.`, 'success')
    } catch (err) {
      notify(err.message || 'Impossible de créer le tag.', 'danger')
    } finally {
      setBusy(false)
    }
  }

  const handleDeleteTag = async (tagName) => {
    setBusy(true)
    try {
      await api.deleteTag(tagName)
      if (onRefresh) onRefresh()
      notify(`Tag « ${tagName} » supprimé.`, 'info')
    } catch (err) {
      notify(err.message || 'Impossible de supprimer le tag.', 'danger')
    } finally {
      setBusy(false)
    }
  }

  const handleAssignTagMember = async (tagName) => {
    const username = selectedUserByTag[tagName]
    if (!username) return
    setBusy(true)
    try {
      await api.manageTagMember(tagName, username, 'assign')
      setSelectedUserByTag((prev) => ({ ...prev, [tagName]: '' }))
      if (onRefresh) onRefresh()
      notify(`Utilisateur ajouté au tag « ${tagName} ».`, 'success')
    } catch (err) {
      notify(err.message || "Impossible d'ajouter l'utilisateur.", 'danger')
    } finally {
      setBusy(false)
    }
  }

  const handleRemoveTagMember = async (tagName, username) => {
    setBusy(true)
    try {
      await api.manageTagMember(tagName, username, 'unassign')
      if (onRefresh) onRefresh()
      notify(`Utilisateur retiré du tag « ${tagName} ».`, 'info')
    } catch (err) {
      notify(err.message || "Impossible de retirer l'utilisateur.", 'danger')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="classes-stack">
      <Card
        title="Tags"
        subtitle="Créez des tags à associer aux utilisateurs et aux classes"
        actions={<Badge tone="neutral">{tags.length} tag{tags.length > 1 ? 's' : ''}</Badge>}
      >
        {canManage && (
          <form className="tag-create-row" onSubmit={handleCreateTag}>
            <input
              type="text"
              value={newTagName}
              onChange={(e) => setNewTagName(e.target.value)}
              placeholder="Nom du nouveau tag…"
              disabled={busy}
            />
            <Button type="submit" variant="primary" size="sm" icon="plus" disabled={busy || !newTagName.trim()}>
              Créer un tag
            </Button>
          </form>
        )}

        {tags.length === 0 ? (
          <div className="class-empty" style={{ marginTop: canManage ? 10 : 0 }}>
            Aucun tag créé pour le moment.
          </div>
        ) : (
          <div className="tags-list">
            {tags.map((tag) => {
              const members = Array.isArray(tag.members) ? tag.members : []
              const assignedSet = new Set(members.map((m) => m.username.toLowerCase()))
              const availableUsers = users.filter((u) => !assignedSet.has((u.username || '').toLowerCase()))
              const studentCount = tag.students_count ?? 0

              return (
                <div className="tag-group-box" key={tag.name}>
                  <div className="tag-group-head">
                    <div className="tag-group-title">
                      <strong>{tag.name}</strong>
                      <Badge tone="brand">{studentCount} élève{studentCount > 1 ? 's' : ''}</Badge>
                      <Badge tone="neutral">{members.length} membre{members.length > 1 ? 's' : ''}</Badge>
                    </div>
                    {canManage && (
                      <IconButton
                        icon="trash"
                        tone="danger"
                        title={`Supprimer le tag ${tag.name}`}
                        disabled={busy}
                        onClick={() => handleDeleteTag(tag.name)}
                      />
                    )}
                  </div>

                  <div className="chips">
                    {members.length === 0 ? (
                      <span className="class-empty">Aucun utilisateur associé</span>
                    ) : (
                      members.map((m) => (
                        <Badge tone="neutral" key={m.username}>
                          <span>{m.display_name || m.username} ({m.role_name || m.role})</span>
                          {canManage && (
                            <button
                              type="button"
                              className="badge-remove"
                              disabled={busy}
                              onClick={() => handleRemoveTagMember(tag.name, m.username)}
                              title={`Retirer ${m.username}`}
                              aria-label={`Retirer ${m.username}`}
                            >
                              ×
                            </button>
                          )}
                        </Badge>
                      ))
                    )}
                  </div>

                  {canManage && availableUsers.length > 0 && (
                    <div className="member-assign-row">
                      <select
                        value={selectedUserByTag[tag.name] || ''}
                        onChange={(e) => setSelectedUserByTag((prev) => ({ ...prev, [tag.name]: e.target.value }))}
                        disabled={busy}
                      >
                        <option value="">Ajouter un utilisateur à ce tag…</option>
                        {availableUsers.map((u) => (
                          <option key={u.username} value={u.username}>
                            {u.display_name || u.username} ({u.username}) — {u.effective_role_name || u.role}
                          </option>
                        ))}
                      </select>
                      <Button
                        size="sm"
                        icon="plus"
                        disabled={busy || !selectedUserByTag[tag.name]}
                        onClick={() => handleAssignTagMember(tag.name)}
                      >
                        Ajouter
                      </Button>
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        )}
      </Card>
    </div>
  )
}
