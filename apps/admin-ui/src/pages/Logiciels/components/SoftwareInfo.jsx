import React from 'react'
import { Badge, Button, KeyValue } from '../../../components.jsx'
import { Icon } from '../../../icons.jsx'
import { api } from '../../../api/client.js'

const STATUS = {
  deployed: { label: 'Déployé', tone: 'success' },
  pending: { label: 'En attente', tone: 'warning' },
  draft: { label: 'Brouillon', tone: 'neutral' },
}

export default function SoftwareInfo({ app, notify, onUpdated, onDeleted }) {
  if (!app) {
    return (
      <div className="software-info-panel is-empty">
        <span className="software-info-empty-icon"><Icon name="package" size={22} /></span>
        <strong>Aucun logiciel sélectionné</strong>
        <p>Choisissez un logiciel dans la liste pour afficher sa fiche.</p>
      </div>
    )
  }

  const handleDelete = async () => {
    try {
      await api.deleteApp(app.id)
      if (onDeleted) onDeleted(app.id)
      notify(`${app.name} retiré du catalogue.`, 'info')
    } catch (err) {
      notify(err.message || 'Erreur lors de la suppression.', 'danger')
    }
  }

  const status = STATUS[app.status] || STATUS.draft

  return (
    <div className="software-info-panel">
      <div className="software-info-head">
        {app.icon && (
          <span className="software-info-app-icon">
            {app.icon.startsWith('http') ? (
              <img src={app.icon} alt="" />
            ) : (
              <span>{app.icon}</span>
            )}
          </span>
        )}
        <div className="software-info-meta">
          <div className="software-info-version-source">
            {app.version && app.version !== '—' && <span className="version">{app.version}</span>}
            {(app.version && app.version !== '—' && app.source) && <span className="sep">•</span>}
            {app.source && app.source !== '—' && <span className="source">{app.source}</span>}
            {!app.version && !app.source && <span className="muted">Version / source inconnue</span>}
          </div>
          <div className="software-info-id">{app.id} · {app.format || 'Paquet .deb'}</div>
        </div>
        <Badge tone={status.tone} dot>{status.label}</Badge>
      </div>

      {app.description && <p className="software-info-description">{app.description}</p>}

      <h4 className="software-info-heading">Fiche technique & déploiement</h4>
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