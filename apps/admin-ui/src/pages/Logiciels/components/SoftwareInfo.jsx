import React, { useState } from 'react'
import { Badge, Button, KeyValue } from '../../../components.jsx'
import { Icon } from '../../../icons.jsx'
import { api } from '../../../api/client.js'

const STATUS = {
  deployed: { label: 'Déployé', tone: 'success' },
  pending: { label: 'En attente', tone: 'warning' },
  draft: { label: 'Brouillon', tone: 'neutral' },
}

const AVAILABLE_ROLES = [
  { id: 'eleve', label: 'Élèves' },
  { id: 'prof', label: 'Enseignants' },
  { id: 'viesco', label: 'Vie scolaire' },
  { id: 'administration', label: 'Administration' },
  { id: 'admin', label: 'Admins' },
]

export default function SoftwareInfo({ app, notify, onUpdated, onDeleted }) {
  if (!app) {
    return (
      <div className="software-info-panel is-empty">
        <span className="software-info-empty-icon"><Icon name="package" size={22} /></span>
        <strong>Aucune application sélectionnée</strong>
        <p>Choisissez une application dans la liste pour afficher sa fiche.</p>
      </div>
    )
  }

  const [currentRoles, setCurrentRoles] = useState(app.allowed_roles || ['admin'])

  const handleDelete = async () => {
    try {
      await api.deleteApp(app.id)
      if (onDeleted) onDeleted(app.id)
      notify(`${app.name} retiré du catalogue.`, 'info')
    } catch (err) {
      notify(err.message || 'Erreur lors de la suppression.', 'danger')
    }
  }

  const toggleEnabled = async () => {
    try {
      const res = await api.updateApp(app.id, { enabled: !app.enabled })
      if (onUpdated && res?.app) onUpdated(res.app)
      notify(`${app.name} ${app.enabled ? 'désactivé' : 'activé'}.`, 'info')
    } catch (err) {
      notify(err.message || 'Erreur lors du changement d’état.', 'danger')
    }
  }

  const toggleRole = async (roleId) => {
    const next = currentRoles.includes(roleId)
      ? currentRoles.filter((r) => r !== roleId)
      : [...currentRoles, roleId]
    setCurrentRoles(next)
    try {
      const res = await api.updateApp(app.id, { allowed_roles: next })
      if (onUpdated && res?.app) onUpdated(res.app)
      notify(`Rôles mis à jour pour ${app.name}.`, 'success')
    } catch (err) {
      notify(err.message || 'Erreur lors de la mise à jour des rôles.', 'danger')
    }
  }

  const status = STATUS[app.status] || STATUS.draft

  return (
    <div className="software-info-panel">
      <div className="software-info-head">
        {app.icon && (
          <span className="software-info-app-icon">
            {app.icon.startsWith('http') ? <img src={app.icon} alt="" /> : <Icon name={app.icon} size={24} />}
          </span>
        )}
        <div className="software-info-meta">
          <div className="software-info-name-row">
            <strong className="software-info-name">{app.name}</strong>
            <Badge tone={status.tone} dot>{status.label}</Badge>
          </div>
          <div className="software-info-id">{app.id}</div>
          <div className="software-info-provenance">
            {app.source && app.source !== '—' && <span className="source">{app.source}</span>}
            {(app.source && app.source !== '—' && app.format) && <span className="sep">·</span>}
            {app.format && app.format !== '—' && <span className="format">{app.format}</span>}
            {!app.source && !app.format && <span className="muted">Provenance inconnue</span>}
          </div>
          <button type="button" className={`software-info-toggle ${app.enabled !== false ? 'on' : 'off'}`} onClick={toggleEnabled}>
            <Icon name="power" size={12} /> {app.enabled !== false ? 'Activé' : 'Désactivé'}
          </button>
        </div>
      </div>

      {app.description && <p className="software-info-description">{app.description}</p>}

      <h4 className="software-info-heading">Fiche technique</h4>
      <div className="stacked">
        <KeyValue label="Catégorie" value={app.category || '—'} />
        <KeyValue label="Version" value={app.version || '—'} mono />
        <KeyValue label="Format" value={app.format || 'Paquet .deb'} />
        <KeyValue label="Source" value={app.source || 'Dépôt LyuX'} />
        <KeyValue label="Paquet / ID" value={app.package || app.id} mono />
        <KeyValue label="Public cible" value={app.target || 'Tous les postes'} />
        {app.link && <KeyValue label="Lien du projet" value={<span className="mono software-link" title={app.link}>{app.link}</span>} />}
        {app.license && <KeyValue label="Licence" value={app.license} mono />}
        <KeyValue
          label="Arguments de lancement"
          value={app.launchArgs || app.launch_args
            ? <span className="mono software-args" title={app.launchArgs || app.launch_args}>{app.launchArgs || app.launch_args}</span>
            : <span className="muted">Aucun argument</span>}
        />
      </div>

      <h4 className="software-info-heading">Rôles autorisés à exécuter</h4>
      <div className="software-info-roles">
        {AVAILABLE_ROLES.map((r) => (
          <label key={r.id} className="software-info-role">
            <input
              type="checkbox"
              checked={currentRoles.includes(r.id)}
              onChange={() => toggleRole(r.id)}
            />
            <span>{r.label}</span>
          </label>
        ))}
      </div>

      {app.notes && (
        <div className="software-info-note">
          <Icon name="info" size={13} />
          <span>{app.notes}</span>
        </div>
      )}

      <div className="software-info-actions" style={{ display: 'flex', gap: '8px' }}>
        <Button size="sm" icon="trash" onClick={handleDelete}>
          Retirer
        </Button>
      </div>
    </div>
  )
}
