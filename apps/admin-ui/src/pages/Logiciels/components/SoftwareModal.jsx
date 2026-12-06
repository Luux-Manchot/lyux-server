import React, { useEffect, useState } from 'react'
import { Badge, Button, EmptyState, FormField, Modal, Select } from '../../../components.jsx'
import { Icon } from '../../../icons.jsx'
import { api } from '../../../api/client.js'

const SOURCES = [
  { value: 'Flathub', label: 'Flathub (Flatpak)' },
  { value: 'Dépôt Debian', label: 'Dépôt Debian (.deb)' },
  { value: 'Site officiel', label: 'Site officiel / autre' },
]

export default function SoftwareModal({ open, onClose, notify, onAdd, categories = [] }) {
  const [tab, setTab] = useState('store')
  const [storeQuery, setStoreQuery] = useState('')
  const [storeSource, setStoreSource] = useState('all')

  const [storeItems, setStoreItems] = useState([])
  const [storePage, setStorePage] = useState(1)
  const [storeHasMore, setStoreHasMore] = useState(false)
  const [loadingStore, setLoadingStore] = useState(false)
  const [loadingMoreStore, setLoadingMoreStore] = useState(false)

  const [schoolItems, setSchoolItems] = useState([])
  const [schoolPage, setSchoolPage] = useState(1)
  const [schoolHasMore, setSchoolHasMore] = useState(false)
  const [loadingSchool, setLoadingSchool] = useState(false)
  const [loadingMoreSchool, setLoadingMoreSchool] = useState(false)

  const [selectedApps, setSelectedApps] = useState([])
  const [inspectedApp, setInspectedApp] = useState(null)
  const [inspectedDetails, setInspectedDetails] = useState(null)
  const [loadingDetails, setLoadingDetails] = useState(false)
  const [descExpanded, setDescExpanded] = useState(false)
  const [failedIconUrls, setFailedIconUrls] = useState(new Set())
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    setDescExpanded(false)
    if (!inspectedApp) {
      setInspectedDetails(null)
      return undefined
    }
    let cancelled = false
    setLoadingDetails(true)
    setInspectedDetails(null)
    api.getStoreAppDetails(inspectedApp.package || inspectedApp.id, inspectedApp.source || 'Flathub')
      .then((res) => {
        if (!cancelled) setInspectedDetails(res || null)
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoadingDetails(false)
      })
    return () => { cancelled = true }
  }, [inspectedApp])

  const isFailed = (url) => (url ? failedIconUrls.has(url) : false)
  const markFailed = (url) => setFailedIconUrls((prev) => new Set([...prev, url]))

  const initialForm = {
    name: '',
    package: '',
    link: '',
    source: 'Dépôt Debian',
    version: 'latest',
    category: categories[0] || 'Bureautique',
    target: 'Tous les postes',
    launchArgs: '',
    description: '',
  }
  const [form, setForm] = useState(initialForm)

  const update = (key, value) => setForm((current) => ({ ...current, [key]: value }))
  const itemKey = (item) => `${item.source || 'store'}:${item.id || item.package}`

  const mergeUnique = (prev, next) => {
    const seen = new Set(prev.map(itemKey))
    const merged = [...prev]
    for (const item of next) {
      const key = itemKey(item)
      if (!seen.has(key)) {
        seen.add(key)
        merged.push(item)
      }
    }
    return merged
  }

  const runSearch = async (q = storeQuery, src = storeSource, page = 1, append = false) => {
    if (append) setLoadingMoreStore(true)
    else setLoadingStore(true)
    try {
      const res = await api.searchAppStore(q, src, page)
      const items = Array.isArray(res?.items) ? res.items : []
      setStoreItems((prev) => (append ? mergeUnique(prev, items) : items))
      setStorePage(page)
      setStoreHasMore(Boolean(res?.has_more))
    } catch {
      if (!append) setStoreItems([])
      setStoreHasMore(false)
    } finally {
      setLoadingStore(false)
      setLoadingMoreStore(false)
    }
  }

  const runSchoolSearch = async (q = storeQuery, page = 1, append = false) => {
    if (append) setLoadingMoreSchool(true)
    else setLoadingSchool(true)
    try {
      const res = await api.searchSchoolStore(q, page)
      const items = Array.isArray(res?.items) ? res.items : []
      setSchoolItems((prev) => (append ? mergeUnique(prev, items) : items))
      setSchoolPage(page)
      setSchoolHasMore(Boolean(res?.has_more))
    } catch {
      if (!append) setSchoolItems([])
      setSchoolHasMore(false)
    } finally {
      setLoadingSchool(false)
      setLoadingMoreSchool(false)
    }
  }

  useEffect(() => {
    if (open) {
      runSearch('', 'all', 1, false)
      runSchoolSearch('', 1, false)
    }
  }, [open])

  const close = () => {
    setForm({ ...initialForm })
    setSelectedApps([])
    setInspectedApp(null)
    setStoreQuery('')
    onClose()
  }

  const isSelected = (item) => selectedApps.some((s) => itemKey(s) === itemKey(item))

  const toggleSelectApp = (item) => {
    const key = itemKey(item)
    setSelectedApps((prev) => (
      prev.some((s) => itemKey(s) === key)
        ? prev.filter((s) => itemKey(s) !== key)
        : [...prev, item]
    ))
  }

  const handleContentScroll = (e) => {
    const el = e.currentTarget
    if (el.scrollTop + el.clientHeight < el.scrollHeight - 120) return
    if (tab === 'store' && storeHasMore && !loadingStore && !loadingMoreStore) {
      runSearch(storeQuery, storeSource, storePage + 1, true)
    } else if (tab === 'school' && schoolHasMore && !loadingSchool && !loadingMoreSchool) {
      runSchoolSearch(storeQuery, schoolPage + 1, true)
    }
  }

  const submit = async () => {
    if (tab === 'store' || tab === 'school') {
      if (selectedApps.length === 0) {
        notify('Sélectionnez au moins une application.', 'warning')
        return
      }
      setSubmitting(true)
      try {
        for (const app of selectedApps) {
          await onAdd({
            name: app.name,
            package: app.package,
            category: app.category || 'Général',
            source: app.source || 'Flathub',
            format: app.format || 'Flatpak',
            version: app.version && app.version !== 'Dernière version Flathub' ? app.version : 'latest',
            description: app.description || '',
            icon: app.icon || 'package',
            link: app.link || '',
            target: 'Tous les postes',
            allowedRoles: ['admin'],
            launchArgs: '',
          })
        }
        close()
      } finally {
        setSubmitting(false)
      }
      return
    }

    if (!form.name.trim()) {
      notify('Le nom de l’application est obligatoire.', 'warning')
      return
    }
    setSubmitting(true)
    try {
      await onAdd({
        ...form,
        name: form.name.trim(),
        package: form.package.trim(),
        format: form.source === 'Flathub' ? 'Flatpak' : 'Paquet .deb',
        link: form.link.trim(),
        target: form.target.trim() || 'Tous les postes',
        allowedRoles: ['admin'],
        version: form.version.trim() || 'latest',
        launchArgs: form.launchArgs.trim(),
        description: form.description.trim(),
      })
      close()
    } finally {
      setSubmitting(false)
    }
  }

  const addSingleApp = async (app) => {
    if (!app) return
    setSubmitting(true)
    try {
      await onAdd({
        name: app.name,
        package: app.package,
        category: app.category || 'Général',
        source: app.source || 'Flathub',
        format: app.format || 'Flatpak',
        version: app.version && app.version !== 'Dernière version Flathub' ? app.version : 'latest',
        description: app.description || '',
        icon: app.icon || 'package',
        link: app.link || '',
        target: 'Tous les postes',
        allowedRoles: ['admin'],
        launchArgs: '',
      })
      close()
    } finally {
      setSubmitting(false)
    }
  }

  const activeItems = tab === 'school' ? schoolItems : storeItems
  const activeLoading = tab === 'school' ? loadingSchool : loadingStore
  const activeLoadingMore = tab === 'school' ? loadingMoreSchool : loadingMoreStore

  return (
    <Modal
      open={open}
      title="Store"
      onClose={close}
      width="1200px"
    >
      <div className="store-modal-shell">
        <div className="store-modal-body">
        <aside className="store-sidebar">
          <div className="store-search-bar">
            <input
              value={storeQuery}
              onChange={(e) => setStoreQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  if (tab === 'school') runSchoolSearch(storeQuery, 1, false)
                  else runSearch(storeQuery, storeSource, 1, false)
                }
              }}
              placeholder="Rechercher…"
            />
            <Select
              value={storeSource}
              disabled={tab !== 'store'}
              onChange={(val) => {
                setStoreSource(val)
                runSearch(storeQuery, val, 1, false)
              }}
              options={[
                { value: 'all', label: 'Flathub + APT' },
                { value: 'flathub', label: 'Flathub' },
                { value: 'apt', label: 'Debian APT' },
              ]}
            />
          </div>

          <button type="button" className={`store-nav-item ${tab === 'store' ? 'active' : ''}`} onClick={() => setTab('store')}>
            <Icon name="search" size={14} />
            <span>Explorer</span>
          </button>
          <button type="button" className={`store-nav-item ${tab === 'school' ? 'active' : ''}`} onClick={() => setTab('school')}>
            <Icon name="graduation" size={14} />
            <span>Scolaire</span>
          </button>

          <div className="store-sidebar-footer">
            <button type="button" className={`store-nav-item ${tab === 'manual' ? 'active' : ''}`} onClick={() => setTab('manual')}>
              <Icon name="plus" size={14} />
              <span>Ajout manuel</span>
            </button>
          </div>
        </aside>

        <div className="store-content" onScroll={handleContentScroll}>
          {tab === 'store' || tab === 'school' ? (
            <div className="store-pane">
              {activeLoading ? (
                <div className="store-loading">Chargement du catalogue…</div>
              ) : activeItems.length === 0 ? (
                <EmptyState icon="package" title="Aucune application" description="Essayez un autre mot-clé." compact />
              ) : (
                <>
                  <div className="store-grid">
                    {activeItems.map((item) => {
                      const selected = isSelected(item)
                      const inspecting = inspectedApp && itemKey(inspectedApp) === itemKey(item)
                      return (
                        <div
                          key={itemKey(item)}
                          role="button"
                          tabIndex={0}
                          className={`store-card ${selected ? 'selected' : ''} ${inspecting ? 'inspecting' : ''}`}
                          onClick={(e) => {
                            if (e.ctrlKey || e.metaKey) {
                              toggleSelectApp(item)
                              return
                            }
                            setInspectedApp(inspecting ? null : item)
                          }}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter' || e.key === ' ') {
                              e.preventDefault()
                              setInspectedApp(inspecting ? null : item)
                            }
                          }}
                        >
                          <label className="store-card-checkbox" onClick={(e) => e.stopPropagation()} title="Cocher pour ajouter">
                            <input
                              type="checkbox"
                              checked={selected}
                              onChange={() => toggleSelectApp(item)}
                              aria-label={`Sélectionner ${item.name}`}
                            />
                          </label>
                          <div className="store-card-icon">
                            {item.icon && !isFailed(item.icon) ? (
                              <img src={item.icon} alt="" onError={() => markFailed(item.icon)} />
                            ) : (
                              <Icon name="package" size={20} />
                            )}
                          </div>
                          <div className="store-card-body">
                            <div className="store-card-head">
                              <strong>{item.name}</strong>
                              <Badge tone={item.format === 'Flatpak' ? 'info' : 'neutral'}>{item.format}</Badge>
                            </div>
                            <small className="mono">{item.package}</small>
                            <p>{item.description || 'Application disponible sur le dépôt.'}</p>
                          </div>
                        </div>
                      )
                    })}
                  </div>
                  {activeLoadingMore && (
                    <div className="store-loading-more">Chargement de la suite…</div>
                  )}
                </>
              )}
            </div>
          ) : (
            <div className="store-manual-form">
              <div className="form-grid">
                <FormField label="Nom de l’application">
                  <input value={form.name} onChange={(event) => update('name', event.target.value)} placeholder="Nom" />
                </FormField>
                <FormField label="Identifiant paquet (.deb ou Flatpak ID)">
                  <input value={form.package} onChange={(event) => update('package', event.target.value)} placeholder="Identifiant du paquet" />
                </FormField>
                <FormField label="Source">
                  <Select value={form.source} onChange={(value) => update('source', value)} options={SOURCES} />
                </FormField>
                <FormField label="Catégorie">
                  <Select
                    value={form.category}
                    onChange={(value) => update('category', value)}
                    options={(categories.length > 0 ? categories : ['Bureautique', 'Internet', 'Sciences', 'Système']).map((item) => ({ value: item, label: item }))}
                  />
                </FormField>
                <FormField label="Version">
                  <input value={form.version} onChange={(event) => update('version', event.target.value)} placeholder="latest" />
                </FormField>
                <FormField label="Public cible">
                  <input value={form.target} onChange={(event) => update('target', event.target.value)} placeholder="Tous les postes" />
                </FormField>
              </div>
              <FormField label="Lien du logiciel">
                <input type="url" value={form.link} onChange={(event) => update('link', event.target.value)} placeholder="https://…" />
              </FormField>
              <FormField label="Arguments de lancement">
                <input value={form.launchArgs} onChange={(event) => update('launchArgs', event.target.value)} placeholder="Optionnel" />
              </FormField>
              <FormField label="Description">
                <input value={form.description} onChange={(event) => update('description', event.target.value)} placeholder="Courte description" />
              </FormField>
            </div>
          )}
        </div>

        {(tab === 'store' || tab === 'school') && inspectedApp && (
          <aside className="store-detail-drawer">
            <div className="store-detail-drawer-head">
              <div className="store-detail-drawer-title">
                <div className="store-card-icon">
                  {inspectedApp.icon && !isFailed(inspectedApp.icon) ? (
                    <img src={inspectedApp.icon} alt="" onError={() => markFailed(inspectedApp.icon)} />
                  ) : (
                    <Icon name="package" size={20} />
                  )}
                </div>
                <div>
                  <strong>{inspectedApp.name}</strong>
                  <small className="mono">{inspectedApp.package}</small>
                </div>
              </div>
              <button type="button" className="store-drawer-close" onClick={() => setInspectedApp(null)} aria-label="Fermer les détails">
                <Icon name="close" size={13} />
              </button>
            </div>

            <div className="store-detail-drawer-body">
              {(() => {
                const fullDesc = inspectedDetails?.description || inspectedApp.description || 'Aucune description disponible.'
                const isLong = fullDesc.length > 160
                return (
                  <div className="store-detail-desc-wrap">
                    <p className={`store-detail-desc ${!descExpanded && isLong ? 'clamped' : ''}`}>
                      {fullDesc}
                    </p>
                    {isLong && (
                      <button
                        type="button"
                        className="store-desc-toggle"
                        onClick={() => setDescExpanded((v) => !v)}
                      >
                        {descExpanded ? 'Réduire' : 'Lire la suite'}
                      </button>
                    )}
                  </div>
                )
              })()}

              <div className="store-detail-rows">
                <div className="info-row">
                  <span className="info-label">Dernière version</span>
                  <span className="info-value mono">
                    {loadingDetails
                      ? 'Chargement…'
                      : (inspectedDetails?.latest_version || inspectedApp.version || '—')}
                  </span>
                </div>
                {inspectedDetails?.developer && (
                  <div className="info-row">
                    <span className="info-label">Éditeur</span>
                    <span className="info-value">{inspectedDetails.developer}</span>
                  </div>
                )}
                {inspectedDetails?.license && (
                  <div className="info-row">
                    <span className="info-label">Licence</span>
                    <span className="info-value mono">{inspectedDetails.license}</span>
                  </div>
                )}
                <div className="info-row">
                  <span className="info-label">Source</span>
                  <span className="info-value">{inspectedApp.source || 'Flathub'}</span>
                </div>
                <div className="info-row">
                  <span className="info-label">Format</span>
                  <span className="info-value">{inspectedApp.format || 'Flatpak'}</span>
                </div>
                <div className="info-row">
                  <span className="info-label">Catégorie</span>
                  <span className="info-value">{inspectedApp.category || 'Général'}</span>
                </div>
              </div>

              {(inspectedDetails?.homepage || inspectedApp.link) && (
                <a className="store-detail-link" href={inspectedDetails?.homepage || inspectedApp.link} target="_blank" rel="noreferrer">
                  <Icon name="external" size={12} />
                  <span>Voir la fiche officielle</span>
                </a>
              )}
            </div>

            <div className="store-detail-drawer-foot">
              <Button
                variant={isSelected(inspectedApp) ? 'secondary' : 'default'}
                size="sm"
                icon={isSelected(inspectedApp) ? 'check' : 'plus'}
                disabled={submitting}
                onClick={() => toggleSelectApp(inspectedApp)}
              >
                {isSelected(inspectedApp) ? 'Sélectionné' : 'Sélectionner'}
              </Button>
              <Button
                variant="primary"
                size="sm"
                icon="download"
                disabled={submitting}
                onClick={() => addSingleApp(inspectedApp)}
              >
                Ajouter
              </Button>
            </div>
          </aside>
        )}
      </div>
      </div>

      {(tab === 'manual' || selectedApps.length > 0) && (
        <div className="store-modal-footer">
          {tab !== 'manual' && selectedApps.length > 0 ? (
            <div className="store-footer-selection">
              <Badge tone="brand">{selectedApps.length} sélectionné{selectedApps.length > 1 ? 's' : ''}</Badge>
              <div className="store-selection-chips">
                {selectedApps.map((app) => (
                  <span className="group-chip" key={itemKey(app)}>
                    {app.name}
                    <button type="button" onClick={() => toggleSelectApp(app)} aria-label={`Retirer ${app.name}`}>
                      <Icon name="close" size={10} />
                    </button>
                  </span>
                ))}
              </div>
              <button type="button" className="store-clear-btn" onClick={() => setSelectedApps([])}>
                Tout effacer
              </button>
            </div>
          ) : <div />}

          <div className="store-footer-actions">
            <Button onClick={close} disabled={submitting}>Annuler</Button>
            {tab === 'manual' ? (
              <Button variant="primary" icon="plus" onClick={submit} disabled={submitting || !form.name.trim()}>
                Ajouter
              </Button>
            ) : (
              <Button variant="primary" icon="download" onClick={submit} disabled={submitting || selectedApps.length === 0}>
                {selectedApps.length > 0 ? `Ajouter (${selectedApps.length})` : 'Ajouter'}
              </Button>
            )}
          </div>
        </div>
      )}
    </Modal>
  )
}
