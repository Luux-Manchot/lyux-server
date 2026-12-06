import React, { useEffect, useState } from 'react'
import { Button, PageActions } from '../../components.jsx'
import { api } from '../../api/client.js'
import GeneralTab from './components/GeneralTab.jsx'
import UpdatesTab from './components/UpdatesTab.jsx'
import SecurityTab from './components/SecurityTab.jsx'
import APropos from '../APropos/index.jsx'
import './Reglages.css'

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

  return (
    <>
      <PageActions>
        <Button icon="refresh" onClick={() => { setForm(DEFAULT_FORM_SETTINGS); notify('Valeurs réinitialisées.', 'info') }}>
          Réinitialiser
        </Button>
        <Button variant="primary" icon="save" onClick={handleSave}>
          Enregistrer
        </Button>
      </PageActions>

      <div className="reglages-stack">
        <GeneralTab form={form} set={set} />
        <UpdatesTab form={form} set={set} notify={notify} />
        <SecurityTab
          form={form}
          set={set}
          notify={notify}
          maintenance={maintenance}
          setMaintenance={setMaintenance}
        />
        <APropos />
      </div>
    </>
  )
}
