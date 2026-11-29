import React, { useEffect, useState } from 'react'
import { Badge, Button, Card, EmptyState, Select, Toolbar } from '../../../components.jsx'
import { Icon } from '../../../icons.jsx'
import SoftwareInfo from './SoftwareInfo.jsx'

export default function SoftwarePanel({ notify, search, onSearch, category, onCategoryChange, categories, rows, focusId, onUpdated, onDeleted, onAddApp }) {
  const [selectedId, setSelectedId] = useState(rows[0]?.id || null)

  // Un logiciel ajouté pendant la session devient immédiatement la sélection.
  useEffect(() => {
    if (focusId) setSelectedId(focusId)
  }, [focusId])

  // Si un filtre masque l'application sélectionnée, on passe à la première
  // application visible ; c'est aussi la sélection par défaut de la page.
  useEffect(() => {
    if (!rows.some((app) => app.id === selectedId)) {
      setSelectedId(rows[0]?.id || null)
    }
  }, [rows, selectedId])

  const selectedApp = rows.find((app) => app.id === selectedId) || rows[0] || null

  return (
    <div className="software-split">
      <Card title="Logiciels" subtitle={`${rows.length} logiciel(s)`} actions={<Button variant="primary" size="sm" icon="plus" onClick={onAddApp}>Ajouter</Button>} style={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
        <Toolbar search={search} onSearch={onSearch} placeholder="Rechercher un logiciel…" filters={<Select label="Catégorie" value={category} onChange={onCategoryChange} options={categories.map((item) => ({ value: item, label: item === 'all' ? 'Toutes les catégories' : item }))} />} />
        <div className="software-list">
          {rows.length === 0 ? <EmptyState icon="package" title="Aucun logiciel" description="Aucun logiciel n'est encore configuré." compact /> : rows.map((app) => (
            <button className={`software-item ${app.id === selectedApp?.id ? 'selected' : ''}`} key={app.id} onClick={() => setSelectedId(app.id)}>
              <div className="software-item-icon">
                {app.icon ? (app.icon.startsWith('http') ? <img src={app.icon} alt="" /> : <Icon name={app.icon} size={20} />) : <span>📦</span>}
              </div>
              <div className="software-item-meta">
                <strong>{app.name}</strong>
                <small className="mono">{app.id}</small>
                {app.description && <span className="software-item-desc">{app.description}</span>}
              </div>
              <Badge tone={app.status === 'deployed' ? 'success' : app.status === 'pending' ? 'warning' : 'neutral'} dot>{app.status === 'deployed' ? 'Déployé' : app.status === 'pending' ? 'En attente' : 'Brouillon'}</Badge>
              <button type="button" className={`software-item-toggle ${app.enabled !== false ? 'on' : 'off'}`} onClick={(e) => { e.stopPropagation(); onUpdated({ id: app.id, enabled: !app.enabled }) }}>
                <Icon name="power" size={11} />
              </button>
            </button>
          ))}
        </div>
      </Card>
      <Card title={selectedApp ? selectedApp.name : 'Fiche logiciel'} subtitle={selectedApp ? selectedApp.id : 'Sélectionnez un logiciel'}><SoftwareInfo app={selectedApp} notify={notify} onUpdated={onUpdated} onDeleted={onDeleted} /></Card>
    </div>
  )
}
