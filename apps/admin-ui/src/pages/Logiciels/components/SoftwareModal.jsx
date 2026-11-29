import React, { useEffect, useState } from 'react'
import { Badge, Button, FormField, Modal, Select } from '../../../components.jsx'
import { Icon } from '../../../icons.jsx'
import { api } from '../../../api/client.js'

const SOURCES = [
  { value: 'Flathub', label: 'Flathub (Flatpak)' },
  { value: 'Dépôt Debian', label: 'Dépôt Debian (.deb)' },
  { value: 'Site officiel', label: 'Site officiel / autre' },
]

const SCHOOL_APPS = [
  {
    name: 'Regressi',
    package: 'regressi',
    source: 'Dépôt Debian',
    format: 'Paquet .deb',
    version: 'latest',
    category: 'Physique-Chimie',
    description: 'Acquisition et traitement de données expérimentales pour le lycée.',
    icon: '📊',
  },
  {
    name: 'Pymecavideo',
    package: 'pymecavideo',
    source: 'Dépôt Debian',
    format: 'Paquet .deb',
    version: 'latest',
    category: 'Physique-Chimie',
    description: 'Analyse cinématique de mouvements à partir de vidéos.',
    icon: '🎥',
  },
  {
    name: 'Thonny',
    package: 'thonny',
    source: 'Flathub',
    format: 'Flatpak',
    version: 'latest',
    category: 'Programmation',
    description: 'Environnement Python dédié à l’apprentissage du code.',
    icon: '🐍',
    iconUrl: 'https://thonny.org/img/thonny-logo.svg',
  },
  {
    name: 'Firefox',
    package: 'firefox-esr',
    source: 'Dépôt Debian',
    format: 'Paquet .deb',
    version: 'latest',
    category: 'Internet',
    description: 'Navigateur web ESR pour les établissements scolaires.',
    icon: '🦊',
    iconUrl: 'https://upload.wikimedia.org/wikipedia/commons/thumb/a/a0/Firefox_logo%2C_2019.svg/128px-Firefox_logo%2C_2019.svg.png',
  },
  {
    name: 'LibreOffice',
    package: 'libreoffice',
    source: 'Dépôt Debian',
    format: 'Paquet .deb',
    version: 'latest',
    category: 'Bureautique',
    description: 'Suite bureautique complète (Writer, Calc, Impress…).',
    icon: '📄',
    iconUrl: 'https://upload.wikimedia.org/wikipedia/commons/thumb/4/43/LibreOffice_7.0_icon.svg/128px-LibreOffice_7.0_icon.svg.png',
  },
  {
    name: 'Inkscape',
    package: 'inkscape',
    source: 'Flathub',
    format: 'Flatpak',
    version: 'latest',
    category: 'Graphisme',
    description: 'Éditeur de graphisme vectoriel SVG.',
    icon: '🎨',
    iconUrl: 'https://upload.wikimedia.org/wikipedia/commons/thumb/b/bd/Inkscape_logo_%28wordmark%29.svg/128px-Inkscape_logo_%28wordmark%29.svg.png',
  },
  {
    name: 'GIMP',
    package: 'gimp',
    source: 'Dépôt Debian',
    format: 'Paquet .deb',
    version: 'latest',
    category: 'Graphisme',
    description: 'Traitement d’images et retouche photo.',
    icon: '🖼️',
    iconUrl: 'https://upload.wikimedia.org/wikipedia/commons/thumb/1/1f/Gimp_icon.svg/128px-Gimp_icon.svg.png',
  },
  {
    name: 'VLC',
    package: 'vlc',
    source: 'Dépôt Debian',
    format: 'Paquet .deb',
    version: 'latest',
    category: 'Multimédia',
    description: 'Lecteur multimédia polyvalent.',
    icon: '🎬',
    iconUrl: 'https://upload.wikimedia.org/wikipedia/commons/thumb/f/f6/VLC_logo_and_wordmark.svg/128px-VLC_logo_and_wordmark.svg.png',
  },
  {
    name: 'GeoGebra',
    package: 'geogebra',
    source: 'Dépôt Debian',
    format: 'Paquet .deb',
    version: 'latest',
    category: 'Mathématiques',
    description: 'Géométrie, algèbre et calcul littéral dynamiques.',
    icon: '📐',
  },
  {
    name: 'Scratch',
    package: 'scratch',
    source: 'Dépôt Debian',
    format: 'Paquet .deb',
    version: 'latest',
    category: 'Programmation',
    description: 'Programmation visuelle par blocs pour les débutants.',
    icon: '🐱',
    iconUrl: 'https://upload.wikimedia.org/wikipedia/commons/thumb/8/8d/Scratch_cat.svg/128px-Scratch_cat.svg.png',
  },
]

export default function SoftwareModal({ open, onClose, notify, onAdd, categories = [] }) {
  const [tab, setTab] = useState('store')
  const [storeQuery, setStoreQuery] = useState('')
  const [storeSource, setStoreSource] = useState('all')
  const [storeItems, setStoreItems] = useState([])
  const [loadingStore, setLoadingStore] = useState(false)
  const [selectedStoreApp, setSelectedStoreApp] = useState(null)
  const [failedIconUrls, setFailedIconUrls] = useState(new Set())

   const isFailed = (url) => url ? failedIconUrls.has(url) : false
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
  }
  const [form, setForm] = useState(initialForm)

  const update = (key, value) => setForm((current) => ({ ...current, [key]: value }))

  const runSearch = async (q = storeQuery, src = storeSource) => {
    setLoadingStore(true)
    try {
      const res = await api.searchAppStore(q, src)
      setStoreItems(Array.isArray(res?.items) ? res.items : [])
    } catch {
      setStoreItems([])
    } finally {
      setLoadingStore(false)
    }
  }

  useEffect(() => {
    if (open) {
      runSearch('', 'all')
    }
  }, [open])

  const close = () => {
    setForm({ ...initialForm })
    setSelectedStoreApp(null)
    onClose()
  }

  const addSchoolApp = (app) => {
    onAdd({
      name: app.name,
      package: app.package,
      category: app.category,
      source: app.source,
      format: app.format,
      version: app.version,
      description: app.description,
      icon: app.iconUrl || app.icon,
      link: '',
      target: 'Tous les postes',
      allowedRoles: ['admin'],
      launchArgs: '',
    })
    notify(`${app.name} ajouté au catalogue.`, 'success')
  }

  const submit = () => {
    if (tab === 'store') {
      if (!selectedStoreApp) {
        notify('Sélectionnez d’abord une application dans le Store.', 'warning')
        return
      }
      onAdd({
        name: selectedStoreApp.name,
        package: selectedStoreApp.package,
        category: selectedStoreApp.category || 'Général',
        source: selectedStoreApp.source || 'Flathub',
        format: selectedStoreApp.format || 'Flatpak',
        version: selectedStoreApp.version || 'latest',
        description: selectedStoreApp.description || '',
        icon: selectedStoreApp.icon || '📦',
        link: selectedStoreApp.link || '',
        target: 'Tous les postes',
        allowedRoles: ['admin'],
        launchArgs: '',
      })
      close()
      return
    }

    if (tab === 'school') {
      notify('Cliquez sur « Ajouter » sur la fiche d’un logiciel scolaire.', 'info')
      return
    }

    if (!form.name.trim()) {
      notify('Le nom de l’application est obligatoire.', 'warning')
      return
    }
    onAdd({
      ...form,
      name: form.name.trim(),
      package: form.package.trim(),
      format: form.source === 'Flathub' ? 'Flatpak' : 'Paquet .deb',
      link: form.link.trim(),
      target: form.target.trim() || 'Tous les postes',
      allowedRoles: ['admin'],
      version: form.version.trim() || 'latest',
      launchArgs: form.launchArgs.trim(),
    })
    close()
  }

  return (
    <Modal
      open={open}
      title="Store"
      onClose={close}
      width="900px"
      style={{ maxHeight: '85vh', display: 'flex', flexDirection: 'column' }}
    >
      <div className="store-modal-body" style={{ display: 'flex', height: '520px', overflow: 'hidden' }}>
        <aside className="store-sidebar">
          <div style={{ padding: '12px', borderBottom: '1px solid var(--border)', background: 'var(--surface-3)' }}>
            <div style={{ display: 'flex', gap: '6px', marginBottom: '10px' }}>
              <input
                style={{ flex: 1, padding: '6px 10px', border: '1px solid var(--border-strong)', borderRadius: 'var(--radius-sm)', background: 'var(--surface)', color: 'var(--text)', fontSize: '12px' }}
                value={storeQuery}
                onChange={(e) => setStoreQuery(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && runSearch(storeQuery, storeSource)}
                placeholder="Rechercher…"
              />
              <button type="button" onClick={() => runSearch(storeQuery, storeSource)} style={{ padding: '6px 10px', border: '1px solid var(--border)', borderRadius: 'var(--radius-sm)', background: 'var(--surface-2)', color: 'var(--text)', cursor: 'pointer', fontSize: '11px' }}>
                {loadingStore ? '…' : '🔍'}
              </button>
            </div>
            <Select
              value={storeSource}
              onChange={(val) => {
                setStoreSource(val)
                runSearch(storeQuery, val)
              }}
              options={[
                { value: 'all', label: 'Flathub + APT' },
                { value: 'flathub', label: 'Flathub' },
                { value: 'apt', label: 'Debian APT' },
              ]}
              style={{ width: '100%', fontSize: '11px' }}
            />
          </div>
          <div className="store-nav-item" onClick={() => setTab('store')} className={tab === 'store' ? 'active' : ''}>
            <Icon name="search" size={14} style={{ marginRight: '8px', opacity: tab === 'store' ? 1 : 0.6 }} />
            Explorer
          </div>
          <div className="store-nav-item" onClick={() => setTab('school')} className={tab === 'school' ? 'active' : ''}>
            <Icon name="graduation" size={14} style={{ marginRight: '8px', opacity: tab === 'school' ? 1 : 0.6 }} />
            Scolaire
          </div>
          <div style={{ marginTop: 'auto', padding: '10px 12px', borderTop: '1px solid var(--border)' }}>
            <div className="store-nav-item" onClick={() => setTab('manual')} className={tab === 'manual' ? 'active' : ''}>
              <Icon name="plus" size={14} style={{ marginRight: '8px', opacity: tab === 'manual' ? 1 : 0.6 }} />
              Ajout manuel (.deb / Flatpak)
            </div>
          </div>
        </aside>

        <div className="store-content" style={{ flex: 1, overflowY: 'auto', padding: '16px', minWidth: 0 }}>
          {tab === 'store' ? (
            <div className="form-stack">
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fill, minmax(240px, 1fr))',
                  gap: '10px',
                  maxHeight: '400px',
                  overflowY: 'auto',
                  padding: '4px',
                }}
              >
                {storeItems.map((item) => {
                  const isSel = selectedStoreApp?.id === item.id
                  return (
                    <button
                      key={`${item.source}-${item.id}`}
                      type="button"
                      onClick={() => setSelectedStoreApp(item)}
                      style={{
                        textAlign: 'left',
                        padding: '10px',
                        borderRadius: '8px',
                        border: isSel ? '2px solid var(--accent, #2563eb)' : '1px solid var(--border, #d1d5db)',
                        background: isSel ? 'rgba(37, 99, 235, 0.08)' : 'var(--surface, #fff)',
                        cursor: 'pointer',
                        display: 'flex',
                        gap: '10px',
                        alignItems: 'flex-start',
                      }}
                    >
                      {item.icon && !isFailed(item.icon) ? (
                        <img src={item.icon} alt="" style={{ width: '32px', height: '32px', borderRadius: '6px', objectFit: 'contain' }} onError={(e) => markFailed(item.icon)} />
                      ) : (
                        <span style={{ fontSize: '22px', lineHeight: '32px' }}>📦</span>
                      )}
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', gap: '6px', alignItems: 'center' }}>
                          <strong style={{ fontSize: '13px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {item.name}
                          </strong>
                          <Badge tone={item.format === 'Flatpak' ? 'info' : 'neutral'}>{item.format}</Badge>
                        </div>
                        <small style={{ display: 'block', color: '#6b7280', marginTop: '2px', fontSize: '11px' }}>
                          {item.package}
                        </small>
                        <p style={{ margin: '4px 0 0', fontSize: '12px', color: '#4b5563', display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>
                          {item.description || 'Application disponible sur le dépôt.'}
                        </p>
                      </div>
                    </button>
                  )
                })}
              </div>
            </div>
          ) : tab === 'school' ? (
            <div className="form-stack">
              <p style={{ margin: '0 0 10px', fontSize: '11.5px', color: 'var(--text-muted)' }}>
                Sélectionnez un logiciel éducatif pré-configuré et cliquez sur « Ajouter ».
              </p>
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))',
                  gap: '12px',
                  maxHeight: '400px',
                  overflowY: 'auto',
                  padding: '4px',
                }}
              >
                {SCHOOL_APPS.map((app) => (
                  <div
                    key={app.package}
                    style={{
                      border: '1px solid var(--border)',
                      borderRadius: '8px',
                      background: 'var(--surface)',
                      padding: '12px',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '8px',
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                      {app.iconUrl && !isFailed(app.iconUrl) ? (
                        <img src={app.iconUrl} alt="" style={{ width: '32px', height: '32px', borderRadius: '6px', objectFit: 'contain' }} onError={(e) => markFailed(app.iconUrl)} />
                      ) : (
                        <span style={{ fontSize: '26px' }}>{app.icon}</span>
                      )}
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <strong style={{ fontSize: '13px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', display: 'block' }}>
                          {app.name}
                        </strong>
                        <small style={{ color: 'var(--text-muted)', fontSize: '10.5px', display: 'block' }}>{app.package}</small>
                      </div>
                      <Badge tone={app.format === 'Flatpak' ? 'info' : 'neutral'} style={{ fontSize: '10px' }}>{app.format}</Badge>
                    </div>
                    <p style={{ margin: '0', fontSize: '11px', color: 'var(--text-muted)', display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>
                      {app.description}
                    </p>
                    <div style={{ marginTop: '8px', display: 'flex', justifyContent: 'flex-end' }}>
                      <Button size="sm" variant="primary" icon="plus" onClick={() => addSchoolApp(app)}>
                        Ajouter
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="form-stack">
              <FormField label="Nom de l’application">
                <input value={form.name} onChange={(event) => update('name', event.target.value)} placeholder="Ex. Inkscape" />
              </FormField>
              <FormField label="Identifiant paquet (.deb ou Flatpak ID)" hint="Ex. inkscape ou org.inkscape.Inkscape">
                <input value={form.package} onChange={(event) => update('package', event.target.value)} placeholder="Ex. inkscape" />
              </FormField>
              <FormField label="Source">
                <Select value={form.source} onChange={(value) => update('source', value)} options={SOURCES} />
              </FormField>
              <FormField label="Catégorie">
                <Select
                  value={form.category}
                  onChange={(value) => update('category', value)}
                  options={categories.map((item) => ({ value: item, label: item }))}
                />
              </FormField>
              <FormField label="Lien du logiciel">
                <input type="url" value={form.link} onChange={(event) => update('link', event.target.value)} placeholder="https://exemple.fr/logiciel" />
              </FormField>
              <div style={{ marginTop: '14px', display: 'flex', justifyContent: 'flex-end' }}>
                <Button variant="primary" icon="download" onClick={submit}>
                  Ajouter
                </Button>
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="store-modal-footer">
        <Button onClick={close}>Annuler</Button>
        {tab === 'store' && selectedStoreApp && (
          <Button variant="primary" icon="download" onClick={submit}>
            Ajouter
          </Button>
        )}
        {tab === 'school' && (
          <Button variant="primary" icon="download" onClick={() => {
            notify('Cliquez sur « Ajouter » sur la fiche d’un logiciel scolaire.', 'info')
          }}>
            Ajouter
          </Button>
        )}
      </div>
    </Modal>
  )
}
