import React, { useEffect, useState } from 'react'
import { Badge, Button, FormField, Modal, Select, Toggle } from '../../components.jsx'
import { api } from '../../api/client.js'

export default function ThemeStoreModal({
  open,
  onClose,
  existingIds = new Set(),
  editingTheme = null,
  onSaved,
  notify,
}) {
  const [mode, setMode] = useState('store') // 'store' | 'manual'
  const [query, setQuery] = useState('')
  const [kindFilter, setKindFilter] = useState('all')
  const [results, setResults] = useState([])
  const [searching, setSearching] = useState(false)
  const [saving, setSaving] = useState(false)

  // Formulaire manuel / édition
  const [themeId, setThemeId] = useState('')
  const [name, setName] = useState('')
  const [kind, setKind] = useState('desktop')
  const [swatch, setSwatch] = useState('#0284c7')
  const [downloadUrl, setDownloadUrl] = useState('')
  const [allowedForUsers, setAllowedForUsers] = useState(true)

  useEffect(() => {
    if (!open) return
    if (editingTheme) {
      setMode('manual')
      setThemeId(editingTheme.id || '')
      setName(editingTheme.name || '')
      setKind(editingTheme.kind || 'desktop')
      setSwatch(editingTheme.swatch || '#0284c7')
      setDownloadUrl(editingTheme.download_url || '')
      setAllowedForUsers(editingTheme.allowed_for_users !== false)
    } else {
      setMode('store')
      setThemeId('')
      setName('')
      setKind('desktop')
      setSwatch('#0284c7')
      setDownloadUrl('')
      setAllowedForUsers(true)
      runSearch('', 'all')
    }
  }, [open, editingTheme])

  const runSearch = async (qVal = query, kVal = kindFilter) => {
    setSearching(true)
    try {
      const res = await api.searchThemeStore(qVal, kVal)
      setResults(Array.isArray(res?.results) ? res.results : [])
    } catch (err) {
      notify(err.message || 'Erreur lors de la recherche sur KDE Store.', 'danger')
    } finally {
      setSearching(false)
    }
  }

  const handleAddFromStore = async (item) => {
    setSaving(true)
    try {
      await api.addTheme({
        id: item.id,
        name: item.name,
        kind: item.kind || 'desktop',
        source: item.source || 'KDE Store',
        author: item.author || '',
        swatch: item.swatch || '#0ea5e9',
        preview_url: item.preview_url || '',
        download_url: item.download_url || '',
        allowed_for_users: true,
      })
      notify(`Thème « ${item.name} » ajouté au catalogue.`, 'success')
      onSaved?.()
    } catch (err) {
      notify(err.message || 'Impossible d’ajouter ce thème.', 'danger')
    } finally {
      setSaving(false)
    }
  }

  const handleSaveManual = async (e) => {
    e?.preventDefault()
    if (!name.trim() || (!editingTheme && !themeId.trim())) {
      notify('Identifiant et nom du thème requis.', 'warning')
      return
    }
    setSaving(true)
    try {
      if (editingTheme) {
        await api.updateTheme(editingTheme.id, {
          name: name.trim(),
          kind,
          swatch,
          download_url: downloadUrl.trim(),
          allowed_for_users: allowedForUsers,
        })
        notify(`Thème « ${name.trim()} » mis à jour.`, 'success')
      } else {
        await api.addTheme({
          id: themeId.trim(),
          name: name.trim(),
          kind,
          source: 'Manuel',
          swatch,
          download_url: downloadUrl.trim(),
          allowed_for_users: allowedForUsers,
        })
        notify(`Thème « ${name.trim()} » ajouté au catalogue.`, 'success')
      }
      onSaved?.()
      onClose()
    } catch (err) {
      notify(err.message || 'Erreur lors de l’enregistrement.', 'danger')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={editingTheme ? `Modifier le thème — ${editingTheme.name}` : 'Boutique & Catalogue des thèmes KDE'}
      subtitle={editingTheme ? 'Personnalisez le nom, la couleur ou l’autorisation utilisateur' : 'Recherchez sur KDE Store (store.kde.org) ou ajoutez un thème manuellement'}
      width="820px"
      footer={
        mode === 'manual' ? (
          <>
            <Button onClick={onClose}>Annuler</Button>
            <Button variant="primary" icon="save" disabled={saving} onClick={handleSaveManual}>
              {saving ? 'Enregistrement…' : editingTheme ? 'Enregistrer' : 'Ajouter au catalogue'}
            </Button>
          </>
        ) : (
          <Button onClick={onClose}>Fermer</Button>
        )
      }
    >
      {!editingTheme && (
        <div style={{ display: 'flex', gap: 8, marginBottom: 14 }}>
          <Button
            size="sm"
            variant={mode === 'store' ? 'primary' : 'default'}
            icon="globe"
            onClick={() => setMode('store')}
          >
            Boutique KDE Store
          </Button>
          <Button
            size="sm"
            variant={mode === 'manual' ? 'primary' : 'default'}
            icon="plus"
            onClick={() => setMode('manual')}
          >
            Ajout manuel
          </Button>
        </div>
      )}

      {mode === 'store' ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              runSearch(query, kindFilter)
            }}
            style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}
          >
            <input
              className="input"
              style={{ flex: 2, minWidth: 200 }}
              placeholder="Rechercher un thème (ex: whitesur, sweet, nordic, orchis, sddm…)"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            <Select
              value={kindFilter}
              onChange={(val) => {
                setKindFilter(val)
                runSearch(query, val)
              }}
              options={[
                { value: 'all', label: 'Tous les types' },
                { value: 'desktop', label: 'Bureau KDE' },
                { value: 'login', label: 'Écran de connexion (SDDM)' },
              ]}
            />
            <Button type="submit" variant="primary" icon="search" disabled={searching}>
              {searching ? 'Recherche…' : 'Rechercher'}
            </Button>
          </form>

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fill, minmax(230px, 1fr))',
              gap: 10,
              maxHeight: 400,
              overflowY: 'auto',
              paddingRight: 4,
            }}
          >
            {results.map((item) => {
              const already = existingIds.has(item.id)
              return (
                <div
                  key={`${item.id}-${item.store_id || ''}`}
                  style={{
                    border: '1px solid var(--border)',
                    borderRadius: 8,
                    padding: 10,
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    gap: 8,
                    background: 'var(--bg-soft, rgba(148, 163, 184, 0.04))',
                  }}
                >
                  <div>
                    {item.preview_url ? (
                      <img
                        src={item.preview_url}
                        alt={item.name}
                        style={{
                          width: '100%',
                          height: 110,
                          objectFit: 'cover',
                          borderRadius: 6,
                          marginBottom: 8,
                          background: '#0f172a',
                        }}
                      />
                    ) : (
                      <div
                        style={{
                          width: '100%',
                          height: 60,
                          borderRadius: 6,
                          marginBottom: 8,
                          background: item.swatch || '#0284c7',
                        }}
                      />
                    )}
                    <div style={{ fontWeight: 600, fontSize: 13 }}>{item.name}</div>
                    <div style={{ display: 'flex', gap: 6, marginTop: 4, flexWrap: 'wrap' }}>
                      <Badge tone={item.kind === 'login' ? 'warning' : 'brand'}>
                        {item.kind === 'login' ? 'Connexion SDDM' : 'Bureau KDE'}
                      </Badge>
                      {item.author && <small className="muted">par {item.author}</small>}
                    </div>
                  </div>
                  <Button
                    size="sm"
                    variant={already ? 'default' : 'primary'}
                    icon={already ? 'check' : 'plus'}
                    disabled={already || saving}
                    onClick={() => handleAddFromStore(item)}
                  >
                    {already ? 'Déjà ajouté' : 'Ajouter'}
                  </Button>
                </div>
              )
            })}
            {!searching && results.length === 0 && (
              <p className="muted">Aucun thème trouvé pour cette recherche.</p>
            )}
          </div>
        </div>
      ) : (
        <form onSubmit={handleSaveManual} className="form-stack">
          <div className="form-grid">
            <FormField label="Identifiant technique (LookAndFeel / SDDM)">
              <input
                className="input"
                value={themeId}
                disabled={Boolean(editingTheme)}
                onChange={(e) => setThemeId(e.target.value)}
                placeholder="ex: com.github.vinceliuice.WhiteSur"
              />
            </FormField>
            <FormField label="Nom affiché">
              <input
                className="input"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="ex: WhiteSur Lycée"
              />
            </FormField>
          </div>
          <div className="form-grid">
            <FormField label="Type de thème">
              <Select
                value={kind}
                onChange={setKind}
                options={[
                  { value: 'desktop', label: 'Thème du bureau KDE' },
                  { value: 'login', label: 'Thème de l’écran de connexion (SDDM)' },
                ]}
              />
            </FormField>
            <FormField label="Couleur d’aperçu">
              <input type="color" value={swatch} onChange={(e) => setSwatch(e.target.value)} style={{ height: 38, width: 80 }} />
            </FormField>
          </div>
          <FormField label="URL d’archive / source (optionnel)">
            <input
              className="input"
              value={downloadUrl}
              onChange={(e) => setDownloadUrl(e.target.value)}
              placeholder="https://store.kde.org/..."
            />
          </FormField>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '10px 12px', border: '1px solid var(--border)', borderRadius: 8 }}>
            <div>
              <div style={{ fontWeight: 600, fontSize: 13 }}>Autoriser ce thème pour les utilisateurs</div>
              <small className="muted">Si activé, l’utilisateur pourra choisir ce thème lorsque le bureau n’est pas verrouillé.</small>
            </div>
            <Toggle checked={allowedForUsers} onChange={setAllowedForUsers} label="Autoriser ce thème" />
          </div>
        </form>
      )}
    </Modal>
  )
}
