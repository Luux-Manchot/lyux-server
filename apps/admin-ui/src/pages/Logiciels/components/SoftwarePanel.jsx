import React, { useEffect, useState } from 'react'
import { Badge, Button, Card, EmptyState, Select, Toolbar } from '../../../components.jsx'
import SoftwareInfo from './SoftwareInfo.jsx'

export default function SoftwarePanel({ notify, search, onSearch, category, onCategoryChange, categories, rows, focusId, onUpdated, onDeleted, onAddApp }) {
  const [selectedId, setSelectedId] = useState(rows[0]?.id || null)

  useEffect(() => {
    if (focusId) setSelectedId(focusId)
  }, [focusId])

  useEffect(() => {
    if (!rows.some((app) => app.id === selectedId)) {
      setSelectedId(rows[0]?.id || null)
    }
  }, [rows, selectedId])

  const selectedApp = rows.find((app) => app.id === selectedId) || rows[0] || null

  return (
    <div className="software-split">
      <Card
        title="Logiciels"
        subtitle={`${rows.length} logiciel(s)`}
        actions={
          <Button variant="primary" size="sm" icon="plus" onClick={onAddApp}>
            Ajouter
          </Button>
        }
      >
        <Toolbar
          search={search}
          onSearch={onSearch}
          placeholder="Rechercher un logiciel…"
          filters={
            <Select
              label="Catégorie"
              value={category}
              onChange={onCategoryChange}
              options={categories.map((item) => ({ value: item, label: item === 'all' ? 'Toutes les catégories' : item }))}
            />
          }
        />
        <div className="software-list">
          {rows.length === 0 ? (
            <EmptyState
              icon="package"
              title="Aucun logiciel"
              description="Cliquez sur « Ajouter » pour créer une entrée dans le catalogue."
              compact
            />
          ) : (
            rows.map((app) => {
              const isSelected = app.id === selectedApp?.id
              return (
                <button
                  type="button"
                  className={`software-item ${isSelected ? 'selected' : ''}`}
                  key={app.id}
                  onClick={() => setSelectedId(app.id)}
                >
                  <div className="software-item-icon">
                    {app.icon ? (
                      app.icon.startsWith('http') ? (
                        <img src={app.icon} alt="" style={{ width: '24px', height: '24px', borderRadius: '4px', objectFit: 'contain' }} />
                      ) : (
                        <span style={{ fontSize: '18px', lineHeight: '1' }}>{app.icon}</span>
                      )
                    ) : (
                      <span style={{ fontSize: '18px', lineHeight: '1' }}>📦</span>
                    )}
                  </div>
                  <div className="software-item-meta">
                    <strong>{app.name}</strong>
                    <small className="mono">{app.id}</small>
                    {app.description && <span className="software-item-desc">{app.description}</span>}
                  </div>
                  <Badge tone={app.status === 'deployed' ? 'success' : app.status === 'pending' ? 'warning' : 'neutral'} dot>
                    {app.status === 'deployed' ? 'Déployé' : app.status === 'pending' ? 'En attente' : 'Brouillon'}
                  </Badge>
                </button>
              )
            })
          )}
        </div>
      </Card>

<Card
        title={selectedApp ? selectedApp.name : 'Fiche logiciel'}
        subtitle={selectedApp ? selectedApp.id : 'Sélectionnez un logiciel'}
      >
        <SoftwareInfo app={selectedApp} notify={notify} onUpdated={onUpdated} onDeleted={onDeleted} />
      </Card>
    </div>
  )
}