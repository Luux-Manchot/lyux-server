import React, { useEffect, useMemo, useState } from 'react'
import { Badge, Button, Card, EmptyState } from '../../../components.jsx'
import { Icon } from '../../../icons.jsx'
import SoftwareInfo from './SoftwareInfo.jsx'

export default function SoftwarePanel({
  notify,
  search,
  onSearch,
  category,
  onCategoryChange,
  categories = [],
  sourceFilter = 'all',
  onSourceFilterChange,
  sources = [],
  sortBy = 'name-asc',
  onSortByChange,
  groupBy = 'none',
  onGroupByChange,
  rows,
  focusId,
  onUpdated,
  onDeleted,
  onAddApp,
}) {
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

  const hasActiveFilters = Boolean(
    search.trim() ||
    category !== 'all' ||
    sourceFilter !== 'all' ||
    sortBy !== 'name-asc' ||
    groupBy !== 'none'
  )

  const resetFilters = () => {
    onSearch?.('')
    onCategoryChange?.('all')
    onSourceFilterChange?.('all')
    onSortByChange?.('name-asc')
    onGroupByChange?.('none')
  }

  const groupedRows = useMemo(() => {
    if (groupBy === 'none') return [{ key: 'all', label: null, items: rows }]
    const groupsMap = new Map()
    const pushTo = (key, label, app) => {
      if (!groupsMap.has(key)) groupsMap.set(key, { key, label, items: [] })
      groupsMap.get(key).items.push(app)
    }
    for (const app of rows) {
      if (groupBy === 'category') {
        const cat = app.category || 'Autres'
        pushTo(cat, cat, app)
      } else if (groupBy === 'source') {
        const src = app.source || 'Dépôt LyuX'
        pushTo(src, src, app)
      } else if (groupBy === 'enabled') {
        const isOn = app.enabled !== false
        pushTo(isOn ? 'on' : 'off', isOn ? 'Activés' : 'Désactivés', app)
      }
    }
    return Array.from(groupsMap.values()).sort((a, b) => (a.label || '').localeCompare(b.label || '', 'fr'))
  }, [rows, groupBy])

  const renderSoftwareItem = (app) => (
    <button
      type="button"
      className={`software-item ${app.id === selectedApp?.id ? 'selected' : ''}`}
      key={app.id}
      onClick={() => setSelectedId(app.id)}
    >
      <div className="software-item-icon">
        {app.icon ? (app.icon.startsWith('http') ? <img src={app.icon} alt="" /> : <Icon name={app.icon} size={20} />) : <span>📦</span>}
      </div>
      <div className="software-item-meta">
        <strong>{app.name}</strong>
        <small className="mono">{app.category || app.id}</small>
      </div>
      <Badge tone={app.status === 'deployed' ? 'success' : app.status === 'pending' ? 'warning' : 'neutral'} dot>
        {app.status === 'deployed' ? 'Déployé' : app.status === 'pending' ? 'En attente' : 'Brouillon'}
      </Badge>
    </button>
  )

  return (
    <div className="software-split">
      <Card
        title="Logiciels"
        subtitle={`${rows.length} affiché(s)`}
        actions={
          <Button variant="primary" size="sm" icon="plus" onClick={onAddApp}>
            Ajouter
          </Button>
        }
      >
        <div className="software-filters-bar">
          <div className="software-search-row">
            <div className="software-search-input-wrap">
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
                  className="software-search-clear"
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

          <div className="software-filters-grid">
            <select value={category} onChange={(e) => onCategoryChange(e.target.value)} aria-label="Filtrer par catégorie">
              {categories.map((item) => (
                <option key={item} value={item}>{item === 'all' ? 'Toutes les catégories' : item}</option>
              ))}
            </select>

            <select value={sourceFilter} onChange={(e) => onSourceFilterChange?.(e.target.value)} aria-label="Filtrer par source">
              {sources.map((item) => (
                <option key={item} value={item}>{item === 'all' ? 'Toutes les sources' : item}</option>
              ))}
            </select>

            <select value={sortBy} onChange={(e) => onSortByChange?.(e.target.value)} aria-label="Trier les logiciels">
              <option value="name-asc">Tri : Nom (A → Z)</option>
              <option value="name-desc">Tri : Nom (Z → A)</option>
              <option value="category">Tri : Catégorie</option>
              <option value="source">Tri : Source</option>
            </select>

            <select value={groupBy} onChange={(e) => onGroupByChange?.(e.target.value)} aria-label="Classifier par">
              <option value="none">Vue : Liste simple</option>
              <option value="category">Classer : Par catégorie</option>
              <option value="source">Classer : Par source</option>
              <option value="enabled">Classer : Par état</option>
            </select>
          </div>
        </div>

        <div className="software-list">
          {rows.length === 0 ? (
            <EmptyState icon="package" title="Aucun logiciel" description="Aucun logiciel ne correspond aux filtres." compact />
          ) : (
            groupedRows.map((grp) => (
              <React.Fragment key={grp.key}>
                {grp.label && (
                  <div className="software-group-header">
                    <span>{grp.label}</span>
                    <span>{grp.items.length}</span>
                  </div>
                )}
                {grp.items.map(renderSoftwareItem)}
              </React.Fragment>
            ))
          )}
        </div>
      </Card>

      <Card
        title={selectedApp ? undefined : 'Fiche logiciel'}
        subtitle={selectedApp ? undefined : 'Sélectionnez un logiciel'}
      >
        <SoftwareInfo app={selectedApp} notify={notify} onUpdated={onUpdated} onDeleted={onDeleted} />
      </Card>
    </div>
  )
}
