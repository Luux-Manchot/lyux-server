import React, { useState } from 'react'
import { Badge, Button, EmptyState, IconButton, Modal } from '../../../components.jsx'
import { api } from '../../../api/client.js'

export default function TagsModal({ open, onClose, tags = [], canManage = true, onRefresh, onFilterByTag, notify }) {
  const [newTagName, setNewTagName] = useState('')
  const [editingTag, setEditingTag] = useState(null)
  const [editingDraft, setEditingDraft] = useState('')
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

  const startRename = (tagName) => {
    setEditingTag(tagName)
    setEditingDraft(tagName)
  }

  const commitRename = async () => {
    if (!editingTag) return
    const nextName = editingDraft.trim()
    if (!nextName || nextName === editingTag) {
      setEditingTag(null)
      return
    }
    setBusy(true)
    try {
      await api.renameTag(editingTag, nextName)
      setEditingTag(null)
      if (onRefresh) onRefresh()
      notify(`Tag renommé en « ${nextName} ».`, 'success')
    } catch (err) {
      notify(err.message || 'Impossible de renommer le tag.', 'danger')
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

  const handleFilterTag = (tagName) => {
    if (onFilterByTag) onFilterByTag(tagName)
    onClose()
  }

  return (
    <Modal
      open={open}
      title="Gérer les tags"
      subtitle="Créez, renommez ou filtrez les utilisateurs par tag"
      onClose={onClose}
      width="620px"
      footer={<Button onClick={onClose}>Fermer</Button>}
    >
      <div className="tags-modal-body">
        {canManage && (
          <form className="tags-modal-create" onSubmit={handleCreateTag}>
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
          <EmptyState
            icon="layers"
            title="Aucun tag"
            description="Aucun tag créé pour le moment."
            compact
          />
        ) : (
          <div className="tags-modal-list">
            {tags.map((tag) => {
              const studentCount = tag.students_count ?? 0
              const membersCount = tag.members_count ?? (Array.isArray(tag.members) ? tag.members.length : 0)
              const isEditing = editingTag === tag.name

              return (
                <div className="tag-modal-card" key={tag.name}>
                  <div className="tag-modal-card-head" style={{ marginBottom: 0 }}>
                    <div className="tag-modal-card-title">
                      {isEditing ? (
                        <div className="tag-rename-row">
                          <input
                            autoFocus
                            value={editingDraft}
                            onChange={(e) => setEditingDraft(e.target.value)}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter') {
                                e.preventDefault()
                                commitRename()
                              }
                              if (e.key === 'Escape') setEditingTag(null)
                            }}
                          />
                          <IconButton icon="check" label="Valider" disabled={busy} onClick={commitRename} />
                          <IconButton icon="close" label="Annuler" onClick={() => setEditingTag(null)} />
                        </div>
                      ) : (
                        <strong>{tag.name}</strong>
                      )}
                      <Badge tone="brand">{studentCount} élève{studentCount > 1 ? 's' : ''}</Badge>
                      <Badge tone="neutral">{membersCount} personne{membersCount > 1 ? 's' : ''}</Badge>
                    </div>

                    {!isEditing && (
                      <div style={{ display: 'flex', gap: 4 }}>
                        <IconButton
                          icon="search"
                          label={`Filtrer les utilisateurs avec le tag ${tag.name}`}
                          disabled={busy}
                          onClick={() => handleFilterTag(tag.name)}
                        />
                        {canManage && (
                          <>
                            <IconButton icon="pencil" label={`Modifier ${tag.name}`} disabled={busy} onClick={() => startRename(tag.name)} />
                            <IconButton icon="trash" tone="danger" label={`Supprimer ${tag.name}`} disabled={busy} onClick={() => handleDeleteTag(tag.name)} />
                          </>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>
    </Modal>
  )
}
