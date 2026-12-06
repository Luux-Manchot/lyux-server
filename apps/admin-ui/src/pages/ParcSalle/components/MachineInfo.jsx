import React, { useEffect, useState } from 'react'
import { Badge, Button, EmptyState, KeyValue } from '../../../components.jsx'
import { Icon } from '../../../icons.jsx'

// Panneau de droite : fiche du poste sélectionné, infos matériel éditables et actions directes.
export default function MachineInfo({
  machine,
  building,
  canSsh,
  onSaveMeta,
  onOpenSsh,
  onWakeMachine,
}) {
  const [editingMeta, setEditingMeta] = useState(false)
  const [savingMeta, setSavingMeta] = useState(false)
  const [form, setForm] = useState({
    screen_number: '',
    pc_date: '',
    screen_date: '',
    notes: '',
  })

  useEffect(() => {
    setEditingMeta(false)
    setForm({
      screen_number: machine?.screen_number || '',
      pc_date: machine?.pc_date || '',
      screen_date: machine?.screen_date || '',
      notes: machine?.notes || '',
    })
  }, [machine?.hostname, machine?.screen_number, machine?.pc_date, machine?.screen_date, machine?.notes])

  if (!machine) {
    return (
      <EmptyState
        icon="monitor"
        title="Aucun poste sélectionné"
        description="Cliquez sur un poste du plan pour afficher ses informations et accéder au terminal SSH."
        compact
      />
    )
  }

  const online = machine.status === 'online'
  const session = machine.session && machine.session !== 'Aucune' ? machine.session : 'Aucune session'
  const sessionLabel = machine.session === 'Session libre' ? 'Poste libre' : session

  const handleSave = async (e) => {
    e.preventDefault()
    if (!onSaveMeta) return
    setSavingMeta(true)
    try {
      await onSaveMeta(machine.hostname, form)
      setEditingMeta(false)
    } finally {
      setSavingMeta(false)
    }
  }

  return (
    <div className="machine-info-panel" aria-live="polite">
      <div className="machine-info-head">
        <span className={`machine-icon ${machine.status}`}><Icon name="monitor" size={17} /></span>
        <div className="machine-info-title">
          <strong>{machine.hostname}</strong>
          <small>{machine.ip || 'IP inconnue'} · {building?.name || machine.room}</small>
        </div>
        <Badge tone={online ? 'success' : 'neutral'} dot>
          {online ? 'En ligne' : 'Hors ligne'}
        </Badge>
      </div>

      <div className="machine-info-section">
        <h4>État & Session</h4>
        <KeyValue label="Session" value={sessionLabel} />
        <KeyValue label="Dernière vue" value={machine.lastSeen || '—'} />
        <KeyValue label="Disponibilité" value={machine.uptime || '—'} mono />
        <KeyValue
          label="Mises à jour"
          value={machine.updates > 0
            ? <Badge tone="warning">{machine.updates} en attente</Badge>
            : <Badge tone="success" dot>À jour</Badge>}
        />
      </div>

      <div className="machine-info-section">
        <h4>Réseau & Système</h4>
        <KeyValue label="Adresse IP" value={machine.ip || '—'} mono />
        <KeyValue label="Adresse MAC" value={machine.mac || '—'} mono />
        <KeyValue label="Client LyuX" value={machine.version || '—'} mono />
        <KeyValue
          label="Admin SSH"
          value={machine.ssh_enabled
            ? <Badge tone="success" dot>Autorisée (CA)</Badge>
            : <Badge tone="neutral">Désactivée</Badge>}
        />
      </div>

      <div className="machine-info-section">
        <div className="machine-info-section-head">
          <h4>Matériel & Inventaire</h4>
          {!editingMeta && (
            <Button size="sm" icon="pencil" onClick={() => setEditingMeta(true)}>
              Modifier
            </Button>
          )}
        </div>

        {editingMeta ? (
          <form className="machine-meta-form" onSubmit={handleSave}>
            <label className="machine-meta-field">
              <span>N° écran</span>
              <input
                type="text"
                className="fleet-edit-input"
                value={form.screen_number}
                onChange={(e) => setForm((p) => ({ ...p, screen_number: e.target.value }))}
                placeholder="Ex. ECR-C14-01"
              />
            </label>
            <div className="machine-meta-grid">
              <label className="machine-meta-field">
                <span>Date du PC</span>
                <input
                  type="date"
                  className="fleet-edit-input"
                  value={form.pc_date}
                  onChange={(e) => setForm((p) => ({ ...p, pc_date: e.target.value }))}
                />
              </label>
              <label className="machine-meta-field">
                <span>Date écran</span>
                <input
                  type="date"
                  className="fleet-edit-input"
                  value={form.screen_date}
                  onChange={(e) => setForm((p) => ({ ...p, screen_date: e.target.value }))}
                />
              </label>
            </div>
            <label className="machine-meta-field">
              <span>Infos complémentaires</span>
              <textarea
                className="fleet-edit-textarea"
                rows={2}
                value={form.notes}
                onChange={(e) => setForm((p) => ({ ...p, notes: e.target.value }))}
                placeholder="Remarques, modèle, garantie, incident..."
              />
            </label>
            <div className="machine-meta-actions">
              <Button size="sm" onClick={() => setEditingMeta(false)}>Annuler</Button>
              <Button size="sm" variant="primary" icon="save" type="submit" disabled={savingMeta}>
                {savingMeta ? 'Enregistrement…' : 'Enregistrer'}
              </Button>
            </div>
          </form>
        ) : (
          <>
            <KeyValue label="N° écran" value={machine.screen_number || '—'} mono />
            <KeyValue label="Date du PC" value={machine.pc_date || '—'} />
            <KeyValue label="Date écran" value={machine.screen_date || '—'} />
            <KeyValue label="Infos complémentaires" value={machine.notes ? '' : '—'} />
            {machine.notes && <div className="machine-notes-box">{machine.notes}</div>}
          </>
        )}
      </div>

      <div className="room-detail-actions">
        {canSsh && (
          <Button variant="primary" icon="server" onClick={() => onOpenSsh(machine.hostname)}>
            Terminal SSH
          </Button>
        )}
        <Button icon="zap" onClick={() => onWakeMachine(machine)}>
          Réveiller
        </Button>
      </div>
    </div>
  )
}
