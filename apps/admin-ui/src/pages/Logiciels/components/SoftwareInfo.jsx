import React, { useEffect, useState } from 'react'
import { Badge, Button, Toggle } from '../../../components.jsx'
import { Icon } from '../../../icons.jsx'
import { api } from '../../../api/client.js'

import { ROLE_TONES } from '../../Utilisateurs/components/constants.js'

const STATUS = {
  deployed: { label: 'Déployé', tone: 'success' },
  pending: { label: 'En attente', tone: 'warning' },
  draft: { label: 'Brouillon', tone: 'neutral' },
}

const DEFAULT_ROLES = [
  { id: 'admin', name: 'Administrateur' },
  { id: 'direction', name: 'Direction' },
  { id: 'enseignant', name: 'Enseignant' },
  { id: 'viesco', name: 'Vie scolaire' },
  { id: 'eleve', name: 'Élève' },
]

function SoftwareInfoRow({ label, value, mono = false, placeholder = '—' }) {
  return (
    <div className="info-row">
      <span className="info-label">{label}</span>
      <span className={`info-value ${mono ? 'mono' : ''} ${value ? '' : 'is-empty'}`} title={typeof value === 'string' ? value : undefined}>
        {value || placeholder}
      </span>
    </div>
  )
}

export default function SoftwareInfo({ app, notify, onUpdated, onDeleted }) {
  const [currentRoles, setCurrentRoles] = useState(app?.allowed_roles || ['admin'])
  const [rolesCatalog, setRolesCatalog] = useState(DEFAULT_ROLES)
  const [rolesOpen, setRolesOpen] = useState(false)
  const [checkingUpdate, setCheckingUpdate] = useState(false)

  useEffect(() => {
    setCurrentRoles(app?.allowed_roles || ['admin'])
    setRolesOpen(false)
  }, [app?.id, app?.allowed_roles])

  useEffect(() => {
    api.getRoles()
      .then((res) => {
        if (Array.isArray(res?.roles) && res.roles.length > 0) {
          setRolesCatalog(res.roles.map((r) => ({ id: r.id, name: r.name || r.id })))
        }
      })
      .catch(() => {})
  }, [])

  if (!app) {
    return (
      <div className="software-info-empty">
        <span className="software-info-empty-icon"><Icon name="package" size={22} /></span>
        <strong>Aucune application sélectionnée</strong>
        <p>Choisissez une application dans la liste pour afficher sa fiche.</p>
      </div>
    )
  }

  const handleDelete = async () => {
    try {
      await api.deleteApp(app.id)
      if (onDeleted) onDeleted(app.id)
      notify(`${app.name} retiré du catalogue.`, 'info')
    } catch (err) {
      notify(err.message || 'Erreur lors de la suppression.', 'danger')
    }
  }

  const toggleEnabled = async () => {
    try {
      const res = await api.updateApp(app.id, { enabled: !app.enabled })
      if (onUpdated && res?.app) onUpdated(res.app)
      notify(`${app.name} ${app.enabled ? 'désactivé' : 'activé'}.`, 'info')
    } catch (err) {
      notify(err.message || 'Erreur lors du changement d’état.', 'danger')
    }
  }

  const toggleRole = async (roleId) => {
    const next = currentRoles.includes(roleId)
      ? currentRoles.filter((r) => r !== roleId)
      : [...currentRoles, roleId]
    setCurrentRoles(next)
    try {
      const res = await api.updateApp(app.id, { allowed_roles: next })
      if (onUpdated && res?.app) onUpdated(res.app)
      notify(`Rôles mis à jour pour ${app.name}.`, 'success')
    } catch (err) {
      notify(err.message || 'Erreur lors de la mise à jour des rôles.', 'danger')
    }
  }

  const toggleAutoUpdate = async () => {
    try {
      const next = app.auto_update === false
      const res = await api.updateApp(app.id, { auto_update: next })
      if (onUpdated) onUpdated(res?.app || { id: app.id, auto_update: next })
      notify(`Mises à jour automatiques ${next ? 'activées' : 'désactivées'} pour ${app.name}.`, 'info')
    } catch (err) {
      notify(err.message || 'Erreur lors de la mise à jour.', 'danger')
    }
  }

  const handleCheckUpdate = async (applyUpdate = false) => {
    setCheckingUpdate(true)
    try {
      const res = await api.checkAppUpdate(app.id, applyUpdate)
      if (onUpdated && res?.app) onUpdated(res.app)
      if (res?.app?.up_to_date) {
        notify(`${app.name} est à jour (${res.app.version}).`, 'success')
      } else {
        notify(`Nouvelle version disponible pour ${app.name} : ${res?.app?.latest_version || '—'}.`, 'warning')
      }
    } catch (err) {
      notify(err.message || 'Impossible de vérifier la mise à jour.', 'danger')
    } finally {
      setCheckingUpdate(false)
    }
  }

  const roleName = (id) => rolesCatalog.find((r) => r.id === id)?.name || id
  const status = STATUS[app.status] || STATUS.draft
  const upToDate = app.up_to_date !== false
  const latestVer = app.latest_version || app.version || '—'
  const provenance = [app.source && app.source !== '—' ? app.source : null, app.format && app.format !== '—' ? app.format : null]
    .filter(Boolean)
    .join(' · ')

  return (
    <div className="software-detail">
      <div className="software-detail-head">
        <div className="software-detail-identity">
          <span className="software-info-app-icon">
            {app.icon
              ? (app.icon.startsWith('http') ? <img src={app.icon} alt="" /> : <Icon name={app.icon} size={22} />)
              : <Icon name="package" size={22} />}
          </span>
          <div>
            <h4>{app.name}</h4>
            <small className="mono">{app.id}{provenance ? ` · ${provenance}` : ''}</small>
          </div>
        </div>
        <div className="software-detail-badges">
          <Badge tone={status.tone} dot>{status.label}</Badge>
          <div className="software-switch-wrap">
            <span className="muted" style={{ fontSize: 11.5 }}>{app.enabled !== false ? 'Activé' : 'Désactivé'}</span>
            <Toggle
              checked={app.enabled !== false}
              onChange={toggleEnabled}
              label={`Activer ou désactiver ${app.name}`}
            />
          </div>
        </div>
      </div>

      {app.description && <p className="software-info-description">{app.description}</p>}

      <section className="detail-section">
        <h5 className="detail-section-title">
          <Icon name="shield" size={13} />
          Rôles autorisés
        </h5>

        <div className="info-row role-row">
          <span className="info-label">Rôle(s)</span>
          <span className="role-picker">
            <button
              type="button"
              className="role-picker-toggle"
              aria-expanded={rolesOpen}
              onClick={() => setRolesOpen((v) => !v)}
            >
              <span className="role-picker-chips">
                {currentRoles.length === 0 ? (
                  <span className="info-value is-empty">Aucun rôle</span>
                ) : (
                  currentRoles.map((rid) => (
                    <Badge key={rid} tone={ROLE_TONES[rid] || 'neutral'} dot>{roleName(rid)}</Badge>
                  ))
                )}
              </span>
              <Icon name={rolesOpen ? 'chevronUp' : 'chevronDown'} size={11} />
            </button>
            {rolesOpen && (
              <>
                <div className="picker-backdrop" onClick={() => setRolesOpen(false)} />
                <div className="role-picker-panel" role="group" aria-label="Rôles autorisés">
                  {rolesCatalog.map((r) => {
                    const checked = currentRoles.includes(r.id)
                    return (
                      <label key={r.id} className={`role-picker-option ${checked ? 'checked' : ''}`}>
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleRole(r.id)}
                        />
                        <Badge tone={ROLE_TONES[r.id] || 'neutral'} dot>{r.name}</Badge>
                      </label>
                    )
                  })}
                  <p className="role-picker-hint">Seuls les rôles cochés peuvent exécuter l’application.</p>
                </div>
              </>
            )}
          </span>
        </div>
      </section>

      <section className="detail-section">
        <h5 className="detail-section-title">
          <Icon name="cube" size={13} />
          Fiche technique
        </h5>
        <SoftwareInfoRow label="Catégorie" value={app.category} />
        <SoftwareInfoRow label="Version installée" value={app.version} mono />
        <SoftwareInfoRow label="Dernière version" value={latestVer} mono />
        <div className="info-row">
          <span className="info-label">État des mises à jour</span>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
            <Badge tone={upToDate ? 'success' : 'warning'} dot>
              {upToDate ? 'À jour' : 'Mise à jour disponible'}
            </Badge>
            <Button
              size="sm"
              icon="refresh"
              disabled={checkingUpdate}
              onClick={() => handleCheckUpdate(!upToDate)}
            >
              {checkingUpdate ? 'Vérification…' : (upToDate ? 'Vérifier' : 'Mettre à jour')}
            </Button>
          </span>
        </div>
        <div className="info-row">
          <span className="info-label">Mises à jour automatiques</span>
          <span className="software-switch-wrap">
            <span className="muted" style={{ fontSize: 11.5 }}>{app.auto_update !== false ? 'Activées' : 'Manuelles'}</span>
            <Toggle
              checked={app.auto_update !== false}
              onChange={toggleAutoUpdate}
              label={`Mises à jour automatiques pour ${app.name}`}
            />
          </span>
        </div>
        {app.developer && <SoftwareInfoRow label="Éditeur" value={app.developer} />}
        <SoftwareInfoRow label="Format" value={app.format} />
        <SoftwareInfoRow label="Source" value={app.source} />
        <SoftwareInfoRow label="Paquet / ID" value={app.package || app.id} mono />
        <SoftwareInfoRow label="Public cible" value={app.target} />
        {app.link && <SoftwareInfoRow label="Lien du projet" value={app.link} mono />}
        {app.license && <SoftwareInfoRow label="Licence" value={app.license} mono />}
        <SoftwareInfoRow label="Arguments de lancement" value={app.launchArgs || app.launch_args} mono placeholder="Aucun argument" />
      </section>

      {app.notes && (
        <div className="software-info-note">
          <Icon name="info" size={13} />
          <span>{app.notes}</span>
        </div>
      )}

      <section className="detail-section detail-section-danger">
        <div className="software-danger-row">
          <span className="muted" style={{ fontSize: 11.5 }}>Supprimer cette application du catalogue serveur</span>
          <Button size="sm" variant="danger" icon="trash" onClick={handleDelete}>
            Retirer
          </Button>
        </div>
      </section>
    </div>
  )
}
