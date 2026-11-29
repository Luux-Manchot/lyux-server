import React, { useState } from 'react'
import { Badge, Button, Card, Toggle } from '../../components.jsx'
import { Icon } from '../../icons.jsx'
import { api, setToken } from '../../api/client.js'
import '../Setup/Setup.css'
import './Onboarding.css'

const PROFILE_OPTIONS = [
  { value: 'standard', label: 'Standard (Bureautique)' },
  { value: 'nsi', label: 'NSI / Informatique' },
  { value: 'sciences', label: 'Sciences (Physique / SVT)' },
  { value: 'multimedia', label: 'Multimédia / CDI' },
  { value: 'atelier', label: 'Ateliers technologiques' },
]

export default function Onboarding({ bootstrap, currentUser, onAuthenticated, onCompleted }) {
  const needsSupreme = !bootstrap?.has_supreme_admin
  const [step, setStep] = useState(needsSupreme ? 'supreme' : 'identity')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  // Étape 1 : Administrateur Suprême
  const [adminForm, setAdminForm] = useState({
    username: '',
    display_name: '',
    email: '',
    password: '',
    confirm: '',
  })

  // Étape 2-3 : Établissement & Réseau (vierge, uniquement IP réelle détectée)
  const detectedIp = bootstrap?.detected_ip || ''
  const [setupForm, setSetupForm] = useState({
    school_name: '',
    uai_code: '',
    academy: '',
    school_year: '2026 – 2027',
    domain: 'lyux.lan',
    admin_email: '',
    timezone: 'Europe/Paris',
    network: {
      server_ip: detectedIp,
      subnet: '192.168.10.0/24',
      gateway: '',
      dns: detectedIp,
    },
    modules: {
      samba_ad: true,
      glpi: true,
      uptime_kuma: true,
      apt_cache: true,
      veyon: true,
      sso: false,
    },
    enrollment_enabled: true,
    auto_update: true,
    update_window: '22:00 – 05:00',
  })

  // Étape 4 : Structure initiale (vide par défaut, aucune donnée fictive)
  const [buildings, setBuildings] = useState([])
  const [rooms, setRooms] = useState([])
  const [newBldName, setNewBldName] = useState('')
  const [newRoomId, setNewRoomId] = useState('')
  const [newRoomBld, setNewRoomBld] = useState('')
  const [newRoomProfile, setNewRoomProfile] = useState('standard')
  const [newRoomCapacity, setNewRoomCapacity] = useState(24)

  const steps = [
    ...(needsSupreme ? [{ id: 'supreme', num: 1, title: 'Administrateur Suprême', subtitle: 'Compte fondateur protégé' }] : []),
    { id: 'identity', num: needsSupreme ? 2 : 1, title: 'Établissement', subtitle: 'Identité du lycée' },
    { id: 'network', num: needsSupreme ? 3 : 2, title: 'Réseau & Services', subtitle: 'IP, AD, GLPI, cache' },
    { id: 'topology', num: needsSupreme ? 4 : 3, title: 'Bâtiments & Salles', subtitle: 'Optionnel au démarrage' },
    { id: 'summary', num: needsSupreme ? 5 : 4, title: 'Validation', subtitle: 'Mise en service' },
  ]

  const handleCreateSupreme = async (e) => {
    e.preventDefault()
    setError('')
    const username = adminForm.username.trim().toLowerCase()
    const displayName = adminForm.display_name.trim()
    if (!/^[a-z0-9._-]{3,32}$/.test(username)) {
      setError('Identifiant invalide (3 à 32 caractères : lettres minuscules, chiffres, ., _, -).')
      return
    }
    if (!displayName) {
      setError('Le nom complet est obligatoire.')
      return
    }
    if (adminForm.password.length < 8) {
      setError('Le mot de passe doit contenir au moins 8 caractères.')
      return
    }
    if (adminForm.password !== adminForm.confirm) {
      setError('Les deux mots de passe ne correspondent pas.')
      return
    }

    setSaving(true)
    try {
      const res = await api.createSupremeAdmin({
        username,
        display_name: displayName,
        email: adminForm.email.trim(),
        password: adminForm.password,
      })
      setToken(res.access_token)
      if (onAuthenticated) onAuthenticated(res.user)
      if (!setupForm.admin_email && adminForm.email.trim()) {
        setSetupForm((prev) => ({ ...prev, admin_email: adminForm.email.trim() }))
      }
      setStep('identity')
    } catch (err) {
      setError(err.message || 'Impossible de créer le compte administrateur suprême.')
    } finally {
      setSaving(false)
    }
  }

  const addBuilding = () => {
    const name = newBldName.trim()
    if (!name) return
    const id = `BAT-${name.replace(/[^A-Za-z0-9]/g, '').slice(0, 4).toUpperCase() || buildings.length + 1}`
    if (buildings.some((b) => b.id === id)) {
      setError(`Le bâtiment ${id} existe déjà.`)
      return
    }
    setError('')
    const next = [...buildings, { id, name, description: '' }]
    setBuildings(next)
    if (!newRoomBld) setNewRoomBld(id)
    setNewBldName('')
  }

  const addRoom = () => {
    const id = newRoomId.trim().toUpperCase()
    const bld = newRoomBld || buildings[0]?.id || ''
    if (!id || !bld) return
    if (rooms.some((r) => r.id === id)) {
      setError(`La salle ${id} existe déjà.`)
      return
    }
    setError('')
    setRooms((prev) => [
      ...prev,
      { id, building_id: bld, profile: newRoomProfile, capacity: Number(newRoomCapacity) || 24, teacher: '' },
    ])
    setNewRoomId('')
  }

  const handleFinishSetup = async () => {
    setError('')
    if (!setupForm.school_name.trim()) {
      setError('Le nom de l’établissement est obligatoire.')
      setStep('identity')
      return
    }
    setSaving(true)
    try {
      const hasTopology = buildings.length > 0 || rooms.length > 0
      const res = await api.saveSetup({
        ...setupForm,
        buildings,
        rooms,
        apply_topology: hasTopology,
      })
      if (onCompleted) onCompleted(res.setup)
    } catch (err) {
      setError(err.message || 'Erreur lors de la finalisation de la configuration.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="onboarding-shell">
      <div className="onboarding-container">
        <div className="onboarding-header">
          <div className="onboarding-brand">
            <div className="login-brand-mark">LX</div>
            <div>
              <h1>Initialisation du serveur LyuX</h1>
              <p>Configuration vierge étape par étape — aucune donnée pré-remplie</p>
            </div>
          </div>
          <Badge tone="warning" dot>Première installation</Badge>
        </div>

        <div className="setup-steps">
          {steps.map((s) => (
            <div
              key={s.id}
              className={`setup-step ${step === s.id ? 'active' : ''}`}
              style={{ cursor: 'default' }}
            >
              <span className="setup-step-num">{s.num}</span>
              <span className="setup-step-text">
                <strong>{s.title}</strong>
                <small>{s.subtitle}</small>
              </span>
            </div>
          ))}
        </div>

        {error && (
          <div className="onboarding-error" role="alert">
            <Icon name="alert" size={15} />
            <span>{error}</span>
          </div>
        )}

        {step === 'supreme' && (
          <Card
            title="Étape 1 — Compte Administrateur Suprême"
            subtitle="Ce premier compte est le fondateur du serveur : il est protégé et ne pourra ni être supprimé ni rétrogradé."
          >
            <form onSubmit={handleCreateSupreme}>
              <div className="form-grid">
                <label className="form-field">
                  <span className="form-label">Identifiant administrateur *</span>
                  <input
                    value={adminForm.username}
                    onChange={(e) => setAdminForm((p) => ({ ...p, username: e.target.value }))}
                    placeholder="ex. admin.fondateur"
                    autoComplete="username"
                    required
                  />
                </label>
                <label className="form-field">
                  <span className="form-label">Nom complet *</span>
                  <input
                    value={adminForm.display_name}
                    onChange={(e) => setAdminForm((p) => ({ ...p, display_name: e.target.value }))}
                    placeholder="ex. Prénom Nom"
                    required
                  />
                </label>
                <label className="form-field">
                  <span className="form-label">Courriel (optionnel)</span>
                  <input
                    type="email"
                    value={adminForm.email}
                    onChange={(e) => setAdminForm((p) => ({ ...p, email: e.target.value }))}
                    placeholder="ex. admin@mon-lycee.fr"
                  />
                </label>
                <div />
                <label className="form-field">
                  <span className="form-label">Mot de passe (8 caractères min.) *</span>
                  <input
                    type="password"
                    value={adminForm.password}
                    onChange={(e) => setAdminForm((p) => ({ ...p, password: e.target.value }))}
                    autoComplete="new-password"
                    required
                  />
                </label>
                <label className="form-field">
                  <span className="form-label">Confirmer le mot de passe *</span>
                  <input
                    type="password"
                    value={adminForm.confirm}
                    onChange={(e) => setAdminForm((p) => ({ ...p, confirm: e.target.value }))}
                    autoComplete="new-password"
                    required
                  />
                </label>
              </div>
              <div className="setup-footer-bar">
                <span className="muted">Compte immuable — rôle Administrateur</span>
                <Button type="submit" variant="primary" icon="shield" disabled={saving}>
                  {saving ? 'Création…' : 'Créer le compte suprême et continuer'}
                </Button>
              </div>
            </form>
          </Card>
        )}

        {step === 'identity' && (
          <Card
            title="Identité de l’établissement"
            subtitle="Renseignez les informations officielles de votre établissement"
          >
            <div className="form-grid">
              <label className="form-field">
                <span className="form-label">Nom de l’établissement *</span>
                <input
                  value={setupForm.school_name}
                  onChange={(e) => setSetupForm((p) => ({ ...p, school_name: e.target.value }))}
                  placeholder="ex. Lycée Victor Hugo"
                  required
                />
              </label>
              <label className="form-field">
                <span className="form-label">Code UAI (RNE)</span>
                <input
                  value={setupForm.uai_code}
                  onChange={(e) => setSetupForm((p) => ({ ...p, uai_code: e.target.value }))}
                  placeholder="ex. 0751234A"
                />
              </label>
              <label className="form-field">
                <span className="form-label">Académie</span>
                <input
                  value={setupForm.academy}
                  onChange={(e) => setSetupForm((p) => ({ ...p, academy: e.target.value }))}
                  placeholder="ex. Académie de Lyon"
                />
              </label>
              <label className="form-field">
                <span className="form-label">Année scolaire</span>
                <input
                  value={setupForm.school_year}
                  onChange={(e) => setSetupForm((p) => ({ ...p, school_year: e.target.value }))}
                />
              </label>
              <label className="form-field">
                <span className="form-label">Domaine local</span>
                <input
                  value={setupForm.domain}
                  onChange={(e) => setSetupForm((p) => ({ ...p, domain: e.target.value }))}
                />
              </label>
              <label className="form-field">
                <span className="form-label">Courriel de contact technique</span>
                <input
                  type="email"
                  value={setupForm.admin_email}
                  onChange={(e) => setSetupForm((p) => ({ ...p, admin_email: e.target.value }))}
                  placeholder="ex. support@mon-lycee.fr"
                />
              </label>
            </div>
            <div className="setup-footer-bar">
              <span className="muted">Connecté en tant que {currentUser?.display_name || currentUser?.username || 'Administrateur Suprême'}</span>
              <Button
                variant="primary"
                icon="chevronRight"
                onClick={() => {
                  if (!setupForm.school_name.trim()) {
                    setError('Le nom de l’établissement est obligatoire.')
                    return
                  }
                  setError('')
                  setStep('network')
                }}
              >
                Suivant : Réseau & Services
              </Button>
            </div>
          </Card>
        )}

        {step === 'network' && (
          <Card title="Réseau & Services serveur" subtitle="Adresse IP détectée sur ce serveur et modules à activer">
            <div className="form-grid">
              <label className="form-field">
                <span className="form-label">Adresse IP du serveur</span>
                <input
                  value={setupForm.network.server_ip}
                  onChange={(e) => setSetupForm((p) => ({ ...p, network: { ...p.network, server_ip: e.target.value } }))}
                  placeholder="ex. 192.168.10.1"
                />
              </label>
              <label className="form-field">
                <span className="form-label">Sous-réseau</span>
                <input
                  value={setupForm.network.subnet}
                  onChange={(e) => setSetupForm((p) => ({ ...p, network: { ...p.network, subnet: e.target.value } }))}
                />
              </label>
              <label className="form-field">
                <span className="form-label">Passerelle</span>
                <input
                  value={setupForm.network.gateway}
                  onChange={(e) => setSetupForm((p) => ({ ...p, network: { ...p.network, gateway: e.target.value } }))}
                  placeholder="ex. 192.168.10.254"
                />
              </label>
              <label className="form-field">
                <span className="form-label">Serveur DNS</span>
                <input
                  value={setupForm.network.dns}
                  onChange={(e) => setSetupForm((p) => ({ ...p, network: { ...p.network, dns: e.target.value } }))}
                />
              </label>
            </div>
            <div className="form-stack" style={{ marginTop: 16 }}>
              <Toggle
                checked={setupForm.modules.samba_ad}
                onChange={() => setSetupForm((p) => ({ ...p, modules: { ...p.modules, samba_ad: !p.modules.samba_ad } }))}
                label="Annuaire Samba Active Directory"
                description="Authentification centralisée et partages réseau."
              />
              <Toggle
                checked={setupForm.modules.glpi}
                onChange={() => setSetupForm((p) => ({ ...p, modules: { ...p.modules, glpi: !p.modules.glpi } }))}
                label="GLPI Inventaire & Tickets"
                description="Suivi du matériel et des incidents."
              />
              <Toggle
                checked={setupForm.modules.apt_cache}
                onChange={() => setSetupForm((p) => ({ ...p, modules: { ...p.modules, apt_cache: !p.modules.apt_cache } }))}
                label="Cache APT local"
                description="Accélère les installations et mises à jour des postes."
              />
              <Toggle
                checked={setupForm.modules.veyon}
                onChange={() => setSetupForm((p) => ({ ...p, modules: { ...p.modules, veyon: !p.modules.veyon } }))}
                label="Supervision Veyon"
                description="Contrôle et verrouillage d’écran en salle."
              />
            </div>
            <div className="setup-footer-bar">
              <Button onClick={() => setStep('identity')}>Précédent</Button>
              <Button variant="primary" icon="chevronRight" onClick={() => setStep('topology')}>
                Suivant : Bâtiments & Salles
              </Button>
            </div>
          </Card>
        )}

        {step === 'topology' && (
          <Card
            title="Bâtiments & Salles (optionnel)"
            subtitle="Vous pouvez préparer vos premiers bâtiments et salles maintenant, ou passer et les créer plus tard."
          >
            <div className="grid-1-1">
              <div>
                <h5 style={{ marginTop: 0 }}>Bâtiments ({buildings.length})</h5>
                <div className="inline-add">
                  <input
                    value={newBldName}
                    onChange={(e) => setNewBldName(e.target.value)}
                    placeholder="Nom (ex. Bâtiment A)"
                  />
                  <Button icon="plus" onClick={addBuilding}>Ajouter</Button>
                </div>
                <div className="topology-list" style={{ marginTop: 10 }}>
                  {buildings.length === 0 ? (
                    <p className="muted">Aucun bâtiment ajouté.</p>
                  ) : buildings.map((b) => (
                    <div key={b.id} className="topology-item">
                      <span><strong>{b.name}</strong> <small className="mono muted">({b.id})</small></span>
                      <Button size="sm" onClick={() => setBuildings((prev) => prev.filter((x) => x.id !== b.id))}>Retirer</Button>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h5 style={{ marginTop: 0 }}>Salles ({rooms.length})</h5>
                <div className="inline-add-grid">
                  <input
                    value={newRoomId}
                    onChange={(e) => setNewRoomId(e.target.value)}
                    placeholder="Salle (ex. A101)"
                    disabled={buildings.length === 0}
                  />
                  <select
                    value={newRoomBld}
                    onChange={(e) => setNewRoomBld(e.target.value)}
                    disabled={buildings.length === 0}
                  >
                    {buildings.length === 0 ? <option value="">Ajoutez un bâtiment</option> : null}
                    {buildings.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                  </select>
                  <select value={newRoomProfile} onChange={(e) => setNewRoomProfile(e.target.value)}>
                    {PROFILE_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                  </select>
                  <input
                    type="number"
                    min="1"
                    max="60"
                    value={newRoomCapacity}
                    onChange={(e) => setNewRoomCapacity(e.target.value)}
                  />
                  <Button icon="plus" disabled={buildings.length === 0} onClick={addRoom}>Ajouter</Button>
                </div>
                <div className="topology-list" style={{ marginTop: 10 }}>
                  {rooms.length === 0 ? (
                    <p className="muted">Aucune salle ajoutée.</p>
                  ) : rooms.map((r) => (
                    <div key={r.id} className="topology-item">
                      <span><strong>{r.id}</strong> <small className="muted">· {r.building_id} · {r.profile}</small></span>
                      <Button size="sm" onClick={() => setRooms((prev) => prev.filter((x) => x.id !== r.id))}>Retirer</Button>
                    </div>
                  ))}
                </div>
              </div>
            </div>
            <div className="setup-footer-bar">
              <Button onClick={() => setStep('network')}>Précédent</Button>
              <Button variant="primary" icon="chevronRight" onClick={() => setStep('summary')}>
                Suivant : Validation
              </Button>
            </div>
          </Card>
        )}

        {step === 'summary' && (
          <Card title="Validation & Mise en service" subtitle="Vérifiez les paramètres avant d’ouvrir la console d’administration">
            <div className="onboarding-summary-grid">
              <div className="onboarding-summary-box">
                <small>Administrateur Suprême</small>
                <strong>{currentUser?.display_name || adminForm.display_name}</strong>
                <span className="muted mono">{currentUser?.username || adminForm.username}</span>
              </div>
              <div className="onboarding-summary-box">
                <small>Établissement</small>
                <strong>{setupForm.school_name}</strong>
                <span className="muted">{setupForm.domain} · {setupForm.school_year}</span>
              </div>
              <div className="onboarding-summary-box">
                <small>Réseau</small>
                <strong className="mono">{setupForm.network.server_ip || 'Non défini'}</strong>
                <span className="muted">{setupForm.network.subnet}</span>
              </div>
              <div className="onboarding-summary-box">
                <small>Structure initiale</small>
                <strong>{buildings.length} bâtiment(s), {rooms.length} salle(s)</strong>
                <span className="muted">Modifiable à tout moment dans Parc</span>
              </div>
            </div>
            <div className="setup-footer-bar">
              <Button onClick={() => setStep('topology')}>Précédent</Button>
              <Button variant="primary" icon="check" disabled={saving} onClick={handleFinishSetup}>
                {saving ? 'Finalisation…' : 'Terminer et ouvrir LyuX Administration'}
              </Button>
            </div>
          </Card>
        )}
      </div>
    </div>
  )
}
