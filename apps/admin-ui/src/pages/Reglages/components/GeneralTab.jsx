import React from 'react'
import { Card, FormField, Select } from '../../../components.jsx'
import { Icon } from '../../../icons.jsx'

export default function GeneralTab({ form, set }) {
  return (
    <Card title="Établissement" subtitle="Informations affichées dans le panneau et les communications">
      <div className="form-grid">
        <FormField label="Nom de l'établissement">
          <input value={form.schoolName} onChange={(event) => set('schoolName')(event.target.value)} />
        </FormField>
        <FormField label="Code UAI">
          <input value={form.uaiCode || ''} onChange={(event) => set('uaiCode')(event.target.value)} placeholder="0750000A" />
        </FormField>
        <FormField label="Académie">
          <input value={form.academy || ''} onChange={(event) => set('academy')(event.target.value)} placeholder="Académie" />
        </FormField>
        <FormField label="Année scolaire">
          <input value={form.schoolYear} onChange={(event) => set('schoolYear')(event.target.value)} />
        </FormField>
        <FormField label="Domaine réseau">
          <input value={form.domain || ''} onChange={(event) => set('domain')(event.target.value)} placeholder="lyux.lan" />
        </FormField>
        <FormField label="Adresse de contact">
          <input value={form.contact} onChange={(event) => set('contact')(event.target.value)} />
        </FormField>
        <FormField label="Fuseau horaire">
          <Select value={form.timezone} onChange={set('timezone')} options={['Europe/Paris', 'Europe/London', 'UTC'].map((value) => ({ value, label: value }))} />
        </FormField>
      </div>
      <div className="note-box">
        <Icon name="info" size={18} />
        <p>Ces informations sont utilisées dans les en-têtes, les rapports et les notifications envoyées aux utilisateurs.</p>
      </div>
    </Card>
  )
}
