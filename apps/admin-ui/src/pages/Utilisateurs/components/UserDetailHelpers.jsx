import React, { useEffect, useState } from 'react'
import { IconButton } from '../../../components.jsx'
import { Icon } from '../../../icons.jsx'

export function generateRandomPassword(length = 14) {
  const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#%'
  let out = ''
  for (let i = 0; i < length; i += 1) {
    out += chars[Math.floor(Math.random() * chars.length)]
  }
  return out
}

// `display_name` est stocké « Prénom NOM » : on le découpe au premier espace
// le temps que l'API n'expose pas `first_name` / `last_name` (issue #38).
export function splitDisplayName(displayName) {
  const value = (displayName || '').trim()
  const idx = value.indexOf(' ')
  if (idx === -1) return { first: value, last: '' }
  return { first: value.slice(0, idx), last: value.slice(idx + 1).trim() }
}

export function formatDateTime(iso) {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
}

export function formatDuration(startIso, endIso) {
  const start = new Date(startIso)
  const end = endIso ? new Date(endIso) : new Date()
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return '—'
  const minutes = Math.max(0, Math.round((end.getTime() - start.getTime()) / 60000))
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  if (hours === 0) return `${rest} min`
  return `${hours} h ${String(rest).padStart(2, '0')} min`
}

// Une ligne de fiche : libellé à gauche, valeur à droite, petit crayon si modifiable.
export function InfoRow({ label, value, mono = false, placeholder = '—', disabled = false, editable = false, onSave }) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(value || '')

  useEffect(() => {
    setDraft(value || '')
    setEditing(false)
  }, [value])

  if (!editable) {
    return (
      <div className="info-row">
        <span className="info-label">{label}</span>
        <span className={`info-value ${mono ? 'mono' : ''} ${value ? '' : 'is-empty'}`}>{value || placeholder}</span>
      </div>
    )
  }

  if (!editing) {
    return (
      <div className="info-row">
        <span className="info-label">{label}</span>
        <span className={`info-value ${mono ? 'mono' : ''} ${value ? '' : 'is-empty'}`}>{value || placeholder}</span>
        {!disabled && (
          <IconButton icon="pencil" label={`Modifier : ${label}`} onClick={() => setEditing(true)} />
        )}
      </div>
    )
  }

  const commit = () => {
    setEditing(false)
    if ((draft || '').trim() === (value || '')) return
    onSave((draft || '').trim())
  }

  return (
    <div className="info-row is-editing">
      <span className="info-label">{label}</span>
      <span className="info-edit">
        <input
          autoFocus
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault()
              commit()
            }
            if (event.key === 'Escape') {
              setDraft(value || '')
              setEditing(false)
            }
          }}
        />
        <IconButton icon="check" label="Valider" onClick={commit} />
        <IconButton icon="close" label="Annuler" onClick={() => { setDraft(value || ''); setEditing(false) }} />
      </span>
    </div>
  )
}

// Panneau glissant multi-sélection : un compte peut porter plusieurs rôles.
export function RolePicker({ options, selectedRoles, labelFor, disabled = false, onChange }) {
  const [open, setOpen] = useState(false)

  return (
    <div className="info-row role-row">
      <span className="info-label">Rôle(s)</span>
      <span className="role-picker">
        <button
          type="button"
          className="role-picker-toggle"
          disabled={disabled}
          aria-expanded={open}
          onClick={() => setOpen((value) => !value)}
        >
          <span className="role-picker-chips">
            {selectedRoles.length === 0 ? (
              <span className="info-value is-empty">Aucun rôle</span>
            ) : (
              selectedRoles.map((role) => (
                <Badge key={role} tone={ROLE_TONES[role] || 'neutral'} dot>{labelFor(role)}</Badge>
              ))
            )}
          </span>
          <Icon name={open ? 'chevronUp' : 'chevronDown'} size={11} />
        </button>

        {open && (
          <>
            <div className="picker-backdrop" onClick={() => setOpen(false)} />
            <div className="role-picker-panel" role="group" aria-label="Rôles attribuables">
              {options.map((option) => {
                const checked = selectedRoles.includes(option.value)
                return (
                  <label key={option.value} className={`role-picker-option ${checked ? 'checked' : ''}`}>
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => onChange(option.value)}
                    />
                    <Badge tone={ROLE_TONES[option.value] || 'neutral'} dot>{option.label}</Badge>
                  </label>
                )
              })}
              <p className="role-picker-hint">Le rôle le plus prioritaire s’applique.</p>
            </div>
          </>
        )}
      </span>
    </div>
  )
}

