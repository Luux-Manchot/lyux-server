import React, { useEffect, useState } from 'react'
import { Button, Card } from '../../components.jsx'
import { Icon } from '../../icons.jsx'
import { api } from '../../api/client.js'
import GeneralTab from './components/GeneralTab.jsx'
import UpdatesTab from './components/UpdatesTab.jsx'
import SecurityTab from './components/SecurityTab.jsx'
import APropos from '../APropos/index.jsx'
import './Reglages.css'

const CATEGORIES = [
  { id: 'general', label: 'Établissement', subtitle: 'Nom, UAI, domaine, année scolaire', icon: 'graduation' },
  { id: 'mises-a-jour', label: 'Mises à jour', subtitle: 'Enrôlement, canal et fenêtre', icon: 'download' },
  { id: 'securite', label: 'Sécurité', subtitle: 'Rétention, maintenance et accès', icon: 'shield' },
  { id: 'apropos', label: 'À propos', subtitle: 'LyuX, FlowCreativeStudio et objectif', icon: 'info' },
]

const DEFAULT_FORM_SETTINGS = {
  schoolName: 'Lycée Opération Manchot',
  uaiCode: '',
  academy: '',
  domain: 'lyux.lan',
  schoolYear: '2026 – 2027',
  contact: 'administration@lyux.lan',
  timezone: 'Europe/Paris',
  enrollment: true,
  autoUpdate: true,
  updateWindow: '22:00 – 05:00',
  channel: 'stable',
  retentionDays: '30',
}

export default function Reglages({ notify, onSetupSaved }) {
  const [category, setCategory] = useState('general')
  const [form, setForm] = useState(DEFAULT_FORM_SETTINGS)
  const [setupSnapshot, setSetupSnapshot] = useState(null)
  const [maintenance, setMaintenance] = useState(false)

  useEffect(() => {
    Promise.all([
      api.getSettings().catch(() => null),
      api.getSetup().catch(() => null),
    ]).then(([sys, setup]) => {
      if (setup) setSetupSnapshot(setup)
      setForm((prev) => ({
        ...prev,
        ...(setup ? {
          schoolName: setup.school_name || prev.schoolName,
          uaiCode: setup.uai_code || prev.uaiCode,
          academy: setup.academy || prev.academy,
          domain: setup.domain || prev.domain,
          schoolYear: setup.school_year || prev.schoolYear,
          contact: setup.admin_email || prev.contact,
          timezone: setup.timezone || prev.timezone,
          updateWindow: setup.update_window || prev.updateWindow,
        } : {}),
        ...(sys ? {
          enrollment: sys.enrollment_enabled ?? prev.enrollment,
          autoUpdate: sys.auto_update_clients ?? prev.autoUpdate,
        } : {}),
      }))
    })
  }, [])

  const set = (key) => (value) => setForm((previous) => ({ ...previous, [key]: value }))

  const handleSave = async () => {
    try {
      await api.saveSettings({
        enrollment_enabled: form.enrollment,
        auto_update_clients: form.autoUpdate,
      })
      const setupRes = await api.saveSetup({
        ...(setupSnapshot || {}),
        school_name: form.schoolName.trim() || 'Lycée Opération Manchot',
        uai_code: form.uaiCode.trim(),
        academy: form.academy.trim(),
        domain: form.domain.trim() || 'lyux.lan',
        school_year: form.schoolYear.trim(),
        admin_email: form.contact.trim(),
        timezone: form.timezone,
        enrollment_enabled: form.enrollment,
        auto_update: form.autoUpdate,
        update_window: form.updateWindow,
      })
      if (setupRes?.setup) {
        setSetupSnapshot(setupRes.setup)
        onSetupSaved?.(setupRes.setup)
      }
      notify('Paramètres et informations établissement enregistrés.', 'success')
    } catch (err) {
      notify(err.message || 'Erreur lors de la sauvegarde.', 'danger')
    }
  }

  const activeCategory = CATEGORIES.find((c) => c.id === category) || CATEGORIES[0]

  return (
    <div className="reglages-split">
      <Card title="Paramètres" subtitle={`${CATEGORIES.length} catégories`}>
        <div className="reglages-cat-list">
          {CATEGORIES.map((cat) => (
            <button
              type="button"
              key={cat.id}
              className={`reglages-cat-item ${category === cat.id ? 'selected' : ''}`}
              onClick={() => setCategory(cat.id)}
            >
              <span className="reglages-cat-icon">
                <Icon name={cat.icon} size={16} />
              </span>
              <div className="reglages-cat-meta">
                <strong>{cat.label}</strong>
                <small>{cat.subtitle}</small>
              </div>
            </button>
          ))}
        </div>
      </Card>

      <Card
        title={activeCategory.label}
        subtitle={activeCategory.subtitle}
        actions={category !== 'apropos' && (
          <div style={{ display: 'flex', gap: 8 }}>
            <Button size="sm" icon="refresh" onClick={() => { setForm(DEFAULT_FORM_SETTINGS); notify('Valeurs réinitialisées.', 'info') }}>
              Réinitialiser
            </Button>
            <Button size="sm" variant="primary" icon="save" onClick={handleSave}>
              Enregistrer
            </Button>
          </div>
        )}
      >
        <div className="reglages-detail-scroll">
          {category === 'general' && <GeneralTab form={form} set={set} />}
          {category === 'mises-a-jour' && <UpdatesTab form={form} set={set} notify={notify} />}
          {category === 'securite' && (
            <SecurityTab
              form={form}
              set={set}
              notify={notify}
              maintenance={maintenance}
              setMaintenance={setMaintenance}
            />
          )}
          {category === 'apropos' && <APropos />}
        </div>
      </Card>
    </div>
  )
}
