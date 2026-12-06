import React, { useEffect, useMemo, useState } from 'react'
import { Button } from '../../components.jsx'
import { api } from '../../api/client.js'
import './Logiciels.css'
import SoftwarePanel from './components/SoftwarePanel.jsx'
import SoftwareModal from './components/SoftwareModal.jsx'

const slugify = (value) => value
  .toLowerCase()
  .normalize('NFD')
  .replace(/[\u0300-\u036f]/g, '')
  .replace(/[^a-z0-9]+/g, '-')
  .replace(/^-|-$/g, '')

const normalizeText = (value) => String(value || '')
  .normalize('NFD')
  .replace(/[\u0300-\u036f]/g, '')
  .toLowerCase()
  .trim()

export default function Logiciels({ notify }) {
  const [catalog, setCatalog] = useState([])
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('all')
  const [sourceFilter, setSourceFilter] = useState('all')
  const [sortBy, setSortBy] = useState('name-asc')
  const [groupBy, setGroupBy] = useState('none')
  const [showAppModal, setShowAppModal] = useState(false)
  const [focusId, setFocusId] = useState(null)

  useEffect(() => {
    api.getApps()
      .then((res) => {
        if (Array.isArray(res)) {
          setCatalog(res.map((a) => ({
            enabled: true,
            status: 'deployed',
            category: 'Système',
            version: '—',
            target: 'Tous les postes',
            size: '—',
            source: 'Dépôt LyuX',
            format: 'Paquet .deb',
            ...a,
          })))
        }
      })
      .catch(() => {})
  }, [])

  const categories = useMemo(
    () => ['all', ...new Set(catalog.map((app) => app.category).filter(Boolean))],
    [catalog]
  )

  const sources = useMemo(
    () => ['all', ...new Set(catalog.map((app) => app.source).filter((s) => s && s !== '—'))],
    [catalog]
  )

  const filteredApps = useMemo(() => {
    const term = normalizeText(search)
    const filtered = catalog.filter((app) => {
      if (category !== 'all' && app.category !== category) return false
      if (sourceFilter !== 'all' && app.source !== sourceFilter) return false
      if (!term) return true
      const haystack = normalizeText([
        app.name,
        app.id,
        app.package,
        app.category,
        app.source,
        app.format,
        app.version,
        app.description,
      ].join(' '))
      return haystack.includes(term)
    })

    const sorted = [...filtered]
    sorted.sort((a, b) => {
      if (sortBy === 'name-desc') {
        return (b.name || '').localeCompare(a.name || '', 'fr', { sensitivity: 'base' })
      }
      if (sortBy === 'category') {
        const cmp = (a.category || '').localeCompare(b.category || '', 'fr', { sensitivity: 'base' })
        return cmp !== 0 ? cmp : (a.name || '').localeCompare(b.name || '', 'fr', { sensitivity: 'base' })
      }
      if (sortBy === 'source') {
        const cmp = (a.source || '').localeCompare(b.source || '', 'fr', { sensitivity: 'base' })
        return cmp !== 0 ? cmp : (a.name || '').localeCompare(b.name || '', 'fr', { sensitivity: 'base' })
      }
      return (a.name || '').localeCompare(b.name || '', 'fr', { sensitivity: 'base' })
    })
    return sorted
  }, [catalog, search, category, sourceFilter, sortBy])

  const handleAdd = async (values) => {
    const baseId = slugify(values.name) || 'logiciel'
    let id = baseId
    let suffix = 2
    while (catalog.some((app) => app.id === id)) {
      id = `${baseId}-${suffix++}`
    }

    const payload = {
      id,
      name: values.name,
      package: values.package || id,
      category: values.category,
      version: values.version,
      target: values.target,
      allowed_roles: ['admin'],
      allowed_groups: ['admin'],
      enabled: true,
      source: values.source || 'Dépôt LyuX',
      format: values.format || 'Paquet .deb',
      description: values.description || '',
      icon: values.icon || '📦',
      link: values.link || '',
      launch_args: values.launchArgs || '',
    }

    try {
      const res = await api.addApp(payload)
      const created = res?.app || { ...payload, status: 'pending', launchArgs: values.launchArgs || '' }
      setCatalog((current) => [created, ...current])
      setSearch('')
      setCategory('all')
      setFocusId(created.id)
      notify(`${values.name} ajouté au catalogue serveur.`, 'success')
    } catch (err) {
      notify(err.message || 'Erreur lors de l’ajout du logiciel.', 'danger')
    }
  }

  return (
    <>
      <SoftwarePanel
        notify={notify}
        search={search}
        onSearch={setSearch}
        category={category}
        onCategoryChange={setCategory}
        categories={categories}
        sourceFilter={sourceFilter}
        onSourceFilterChange={setSourceFilter}
        sources={sources}
        sortBy={sortBy}
        onSortByChange={setSortBy}
        groupBy={groupBy}
        onGroupByChange={setGroupBy}
        rows={filteredApps}
        focusId={focusId}
        onUpdated={(updated) =>
          setCatalog((current) => current.map((item) => (item.id === updated.id ? { ...item, ...updated } : item)))
        }
        onDeleted={(deletedId) =>
          setCatalog((current) => current.filter((item) => item.id !== deletedId))
        }
        onAddApp={() => setShowAppModal(true)}
      />

      <SoftwareModal
        open={showAppModal}
        onClose={() => setShowAppModal(false)}
        onAdd={handleAdd}
        notify={notify}
        categories={categories.filter((item) => item !== 'all')}
      />
    </>
  )
}
