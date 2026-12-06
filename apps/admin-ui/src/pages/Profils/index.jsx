import React, { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Badge,
  Button,
  Card,
  FormField,
  IconButton,
  Modal,
  PageActions,
  Select,
  Tabs,
  Toggle,
} from '../../components.jsx'
import { api } from '../../api/client.js'
import ThemeStoreModal from './ThemeStoreModal.jsx'
import DesktopPreview, { WALLPAPER_PRESETS } from './components/DesktopPreview.jsx'
import './Profils.css'

const SCOPE_LABELS = {
  global: 'Global lycée',
  school: 'Établissement',
  role: 'Rôle',
  group: 'Classe / Groupe',
  user: 'Utilisateur',
  machine: 'Poste spécifique',
}

const THEME_SWATCHES = {
  'lyux-ocean': '#0284c7',
  'lyux-dark': '#0f172a',
  'lyux-light': '#e2e8f0',
  'com.github.vinceliuice.Orchis': '#3b82f6',
  'com.github.vinceliuice.Orchis-dark': '#1e293b',
  'com.github.vinceliuice.WhiteSur': '#f8fafc',
  'com.github.vinceliuice.WhiteSur-dark': '#111827',
  'org.kde.breeze.desktop': '#1d99f3',
  'lyux-sddm': '#0369a1',
  breeze: '#1d99f3',
  elarun: '#334155',
}

const SYSTEM_PROFILE_IDS = new Set([
  'global-socle',
  'eleve',
  'enseignant',
  'technicien',
  'nsi',
  'sciences',
  'multimedia',
])

const TABS = [
  { id: 'visual', label: 'Apparence & Restrictions', icon: 'eye' },
  { id: 'desktop', label: 'Bureau & Applications', icon: 'monitor' },
  { id: 'profiles', label: 'Profils & Affectations', icon: 'layers' },
]

const KIOSK_ITEMS = [
  {
    key: 'lock_users_kcm',
    title: 'Bloquer la gestion des utilisateurs',
    desc: 'Masque le module Utilisateurs dans les Paramètres système KDE.',
  },
  {
    key: 'lock_network_kcm',
    title: 'Bloquer les paramètres réseau',
    desc: 'Empêche la modification des cartes réseau, DNS et proxy.',
  },
  {
    key: 'lock_sddm_kcm',
    title: 'Masquer les réglages de l’écran de connexion',
    desc: 'Empêche de modifier SDDM depuis Configuration du système.',
  },
  {
    key: 'lock_updates_kcm',
    title: 'Désactiver les mises à jour KDE standard',
    desc: 'Laisse uniquement la politique de mises à jour pilotée par LyuX.',
  },
  {
    key: 'lock_wallpaper',
    title: 'Verrouiller le fond d’écran & les activités',
    desc: 'Empêche de changer le fond d’écran ou de créer de nouvelles activités.',
  },
  {
    key: 'lock_panels',
    title: 'Verrouiller la barre des tâches & les widgets',
    desc: 'Bloque la suppression ou le déplacement des tableaux de bord Plasma.',
  },
  {
    key: 'disable_shell_access',
    title: 'Désactiver l’accès console depuis Plasma',
    desc: 'Bloque le lancement rapide de commandes shell depuis le bureau.',
  },
]

function SettingSwitchRow({ title, desc, checked, onChange, disabled }) {
  return (
    <div className="setting-switch-row">
      <div className="setting-switch-info">
        <span className="setting-switch-title">{title}</span>
        {desc && <span className="setting-switch-desc">{desc}</span>}
      </div>
      <Toggle checked={checked} onChange={onChange} label={title} disabled={disabled} />
    </div>
  )
}

export default function Profils({ notify, navigate, permissions = {} }) {
  const [tab, setTab] = useState('visual')
  const [profiles, setProfiles] = useState([])
  const [assignments, setAssignments] = useState([])
  const [themes, setThemes] = useState([])
  const [approvedPackages, setApprovedPackages] = useState([])
  const [auditLog, setAuditLog] = useState([])

  const [roles, setRoles] = useState([])
  const [classes, setClasses] = useState([])
  const [users, setUsers] = useState([])
  const [machines, setMachines] = useState([])

  const [selectedId, setSelectedId] = useState('global-socle')
  const [editName, setEditName] = useState('')
  const [editTheme, setEditTheme] = useState('lyux-ocean')
  const [editPackages, setEditPackages] = useState([])
  const [editKiosk, setEditKiosk] = useState(false)
  const [pkgSearch, setPkgSearch] = useState('')
  const [preview, setPreview] = useState(null)
  const [pilotTarget, setPilotTarget] = useState('')
  const [assignType, setAssignType] = useState('role')
  const [assignTarget, setAssignTarget] = useState('')
  const [saving, setSaving] = useState(false)

  const [showNewModal, setShowNewModal] = useState(false)
  const [newId, setNewId] = useState('')
  const [newName, setNewName] = useState('')
  const [newDesc, setNewDesc] = useState('')
  const [newScope, setNewScope] = useState('group')

  // Identité visuelle & Catalogue thèmes
  const [themesCatalog, setThemesCatalog] = useState([])
  const [themeStoreOpen, setThemeStoreOpen] = useState(false)
  const [editingTheme, setEditingTheme] = useState(null)
  const [loginTheme, setLoginTheme] = useState('lyux-sddm')
  const [loginThemePolicy, setLoginThemePolicy] = useState('locked')
  const [desktopTheme, setDesktopTheme] = useState('lyux-ocean')
  const [desktopThemePolicy, setDesktopThemePolicy] = useState('locked')
  const [desktopThemeMode, setDesktopThemeMode] = useState('forced')
  const [wallpaper, setWallpaper] = useState({ preset: 'lyux-ocean', url: '', locked: true })
  const [taskbarPosition, setTaskbarPosition] = useState('bottom')
  const [welcomeApp, setWelcomeApp] = useState({
    mode: 'disabled',
    active_custom_id: '',
    custom_apps: [],
  })
  const [importAppName, setImportAppName] = useState('')
  const [importAppFile, setImportAppFile] = useState(null)
  const [knownApps, setKnownApps] = useState([])
  const [availableLoginThemes, setAvailableLoginThemes] = useState([
    { id: 'lyux-sddm', name: 'LyuX SDDM (Défaut)' },
    { id: 'breeze', name: 'KDE Breeze' },
    { id: 'elarun', name: 'Elarun' },
  ])
  const [kioskRestrictions, setKioskRestrictions] = useState({
    lock_users_kcm: true,
    lock_network_kcm: true,
    lock_sddm_kcm: true,
    lock_updates_kcm: false,
    lock_wallpaper: true,
    lock_panels: true,
    disable_shell_access: false,
  })

  // Applications Lyux
  const [lyuxApps, setLyuxApps] = useState([
    { id: 'welcome', name: 'Bienvenue LyuX', enabled: false, replaceable: true },
    { id: 'support', name: 'Support technique', enabled: true, replaceable: true },
  ])

  // Bureau par défaut (rien d'épinglé par défaut)
  const [taskbarApps, setTaskbarApps] = useState([])
  const [desktopIcons, setDesktopIcons] = useState([])
  const [webShortcuts, setWebShortcuts] = useState([])
  const [newTaskbarApp, setNewTaskbarApp] = useState('')
  const [newDesktopIcon, setNewDesktopIcon] = useState('')
  const [newShortcutName, setNewShortcutName] = useState('')
  const [newShortcutUrl, setNewShortcutUrl] = useState('')

  const canManage = permissions['profiles.manage'] !== false

  const loadProfiles = useCallback(() => {
    api.getProfiles()
      .then((res) => {
        const list = Array.isArray(res?.profiles) ? res.profiles : []
        setProfiles(list)
        setAssignments(Array.isArray(res?.assignments) ? res.assignments : [])
        setThemes(Array.isArray(res?.approved_themes) ? res.approved_themes : [])
        if (Array.isArray(res?.themes_catalog)) {
          setThemesCatalog(res.themes_catalog)
        }
        if (Array.isArray(res?.approved_login_themes) && res.approved_login_themes.length > 0) {
          setAvailableLoginThemes(res.approved_login_themes)
        }
        setApprovedPackages(Array.isArray(res?.approved_packages) ? res.approved_packages : [])
        setKnownApps(Array.isArray(res?.known_apps) ? res.known_apps : [])
        setAuditLog(Array.isArray(res?.audit_log) ? res.audit_log : [])
        const dp = res?.desktop_policy
        if (dp && typeof dp === 'object') {
          if (dp.login_theme) setLoginTheme(dp.login_theme)
          if (dp.login_theme_policy) setLoginThemePolicy(dp.login_theme_policy)
          if (dp.desktop_theme) setDesktopTheme(dp.desktop_theme)
          if (dp.desktop_theme_policy) setDesktopThemePolicy(dp.desktop_theme_policy)
          if (dp.desktop_theme_mode) {
            setDesktopThemeMode(dp.desktop_theme_mode)
          } else if (dp.desktop_theme_policy) {
            setDesktopThemeMode(dp.desktop_theme_policy === 'unlocked' ? 'preset_list' : 'forced')
          }
          if (dp.wallpaper && typeof dp.wallpaper === 'object') {
            setWallpaper({
              preset: dp.wallpaper.preset || 'lyux-ocean',
              url: dp.wallpaper.url || '',
              locked: dp.wallpaper.locked !== false,
            })
          }
          if (dp.taskbar_position) setTaskbarPosition(dp.taskbar_position)
          if (dp.welcome_app && typeof dp.welcome_app === 'object') {
            setWelcomeApp({
              mode: dp.welcome_app.mode || 'disabled',
              active_custom_id: dp.welcome_app.active_custom_id || '',
              custom_apps: Array.isArray(dp.welcome_app.custom_apps) ? dp.welcome_app.custom_apps : [],
            })
          }
          if (Array.isArray(dp.lyux_apps)) setLyuxApps(dp.lyux_apps)
          if (Array.isArray(dp.taskbar_apps)) setTaskbarApps(dp.taskbar_apps)
          if (Array.isArray(dp.desktop_icons)) setDesktopIcons(dp.desktop_icons)
          if (Array.isArray(dp.web_shortcuts)) setWebShortcuts(dp.web_shortcuts)
          if (dp.kiosk_restrictions && typeof dp.kiosk_restrictions === 'object') {
            setKioskRestrictions((prev) => ({ ...prev, ...dp.kiosk_restrictions }))
          }
        }
        if (list.length > 0) {
          setSelectedId((prev) => (list.some((p) => p.id === prev) ? prev : list[0].id))
        }
      })
      .catch((err) => notify(err.message || 'Erreur lors du chargement des profils.', 'danger'))
  }, [notify])

  useEffect(() => {
    loadProfiles()
    api.getRoles().then((r) => Array.isArray(r?.roles) && setRoles(r.roles)).catch(() => {})
    api.getClasses().then((c) => setClasses(Array.isArray(c) ? c : Object.values(c || {}))).catch(() => {})
    api.getUsers().then((u) => Array.isArray(u) && setUsers(u)).catch(() => {})
    api.getMachines().then((m) => {
      if (Array.isArray(m)) {
        setMachines(m)
        if (m.length > 0) setPilotTarget((prev) => prev || m[0].hostname)
      }
    }).catch(() => {})
  }, [loadProfiles])

  const selected = profiles.find((p) => p.id === selectedId) || null

  useEffect(() => {
    if (selected) {
      setEditName(selected.name || selected.id)
      setEditTheme(selected.desktop_theme || 'lyux-ocean')
      setEditPackages(Array.isArray(selected.packages) ? selected.packages : [])
      setEditKiosk(Boolean(selected.kiosk_locked))
      setPreview(null)
    }
  }, [selected?.id, selected?.name, selected?.desktop_theme, selected?.kiosk_locked])

  const targetOptions = useMemo(() => {
    if (assignType === 'global') return [{ value: '*', label: 'Tout le lycée (*)' }]
    if (assignType === 'role') return roles.map((r) => ({ value: r.id, label: r.name }))
    if (assignType === 'group') return classes.map((c) => ({ value: c.id, label: `${c.id}${c.name ? ` — ${c.name}` : ''}` }))
    if (assignType === 'user') return users.map((u) => ({ value: u.username, label: `${u.display_name || u.username} (${u.username})` }))
    if (assignType === 'machine') return machines.map((m) => ({ value: m.hostname, label: `${m.hostname} (${m.ip || m.room || '—'})` }))
    return []
  }, [assignType, roles, classes, users, machines])

  useEffect(() => {
    if (targetOptions.length > 0 && !targetOptions.some((o) => o.value === assignTarget)) {
      setAssignTarget(targetOptions[0].value)
    } else if (targetOptions.length === 0) {
      setAssignTarget('')
    }
  }, [targetOptions, assignTarget])

  const filteredPackages = useMemo(() => {
    const q = pkgSearch.trim().toLowerCase()
    return approvedPackages.filter((pkg) => !q || pkg.toLowerCase().includes(q))
  }, [approvedPackages, pkgSearch])

  const togglePackage = (pkg) => {
    if (!canManage) return
    setEditPackages((prev) => (prev.includes(pkg) ? prev.filter((p) => p !== pkg) : [...prev, pkg]))
  }

  const handlePreview = async () => {
    if (!selected) return
    try {
      const res = await api.previewProfile({
        profile_id: selected.id,
        desktop_theme: editTheme,
        packages: editPackages,
        kiosk_locked: editKiosk,
      })
      setPreview(res)
    } catch (err) {
      notify(err.message || 'Erreur lors de la prévisualisation.', 'danger')
    }
  }

  const handleSave = async () => {
    if (!selected) return
    setSaving(true)
    try {
      await api.saveProfile({
        id: selected.id,
        name: editName,
        description: selected.description,
        scope: selected.scope,
        desktop_theme: editTheme,
        packages: editPackages,
        kiosk_locked: editKiosk,
      })
      notify(`Profil « ${editName} » publié pour tout l’établissement.`, 'success')
      loadProfiles()
    } catch (err) {
      notify(err.message || 'Erreur lors de la publication.', 'danger')
    } finally {
      setSaving(false)
    }
  }

  const handlePilot = async () => {
    if (!selected || !pilotTarget) return
    try {
      const res = await api.pilotProfile({ profile_id: selected.id, hostname: pilotTarget })
      notify(res.message || `Profil appliqué sur ${pilotTarget}.`, 'success')
      loadProfiles()
    } catch (err) {
      notify(err.message || 'Erreur lors du test pilote.', 'danger')
    }
  }

  const handleReset = async () => {
    if (!selected) return
    try {
      await api.resetProfile(selected.id)
      notify(`Profil « ${selected.name} » restauré par défaut.`, 'info')
      loadProfiles()
    } catch (err) {
      notify(err.message || 'Erreur lors de la restauration.', 'danger')
    }
  }

  const handleAssign = async () => {
    if (!selected || !assignTarget) return
    try {
      await api.assignProfile({ profile_id: selected.id, target_type: assignType, target_id: assignTarget })
      notify(`Profil « ${selected.name} » affecté à ${assignTarget}.`, 'success')
      loadProfiles()
    } catch (err) {
      notify(err.message || 'Erreur lors de l’affectation.', 'danger')
    }
  }

  const handleUnassign = async (a) => {
    try {
      await api.unassignProfile({ profile_id: a.profile_id, target_type: a.target_type, target_id: a.target_id })
      notify(`Affectation retirée pour ${a.target_id}.`, 'info')
      loadProfiles()
    } catch (err) {
      notify(err.message || 'Erreur lors du retrait.', 'danger')
    }
  }

  const handleCreateProfile = async () => {
    const cleanId = newId.trim().toLowerCase()
    if (!cleanId || !newName.trim()) {
      notify('Identifiant et nom requis.', 'warning')
      return
    }
    try {
      await api.saveProfile({
        id: cleanId,
        name: newName.trim(),
        description: newDesc.trim(),
        scope: newScope,
        desktop_theme: 'lyux-ocean',
        packages: ['firefox-esr'],
        kiosk_locked: false,
      })
      notify(`Profil « ${newName.trim()} » créé.`, 'success')
      setShowNewModal(false)
      setNewId('')
      setNewName('')
      setNewDesc('')
      setSelectedId(cleanId)
      loadProfiles()
    } catch (err) {
      notify(err.message || 'Erreur lors de la création.', 'danger')
    }
  }

  const handleDeleteProfile = async (prof) => {
    try {
      await api.deleteProfile(prof.id)
      notify(`Profil « ${prof.name} » supprimé.`, 'info')
      loadProfiles()
    } catch (err) {
      notify(err.message || 'Erreur lors de la suppression.', 'danger')
    }
  }

  const toggleLyuxApp = (id) => {
    if (!canManage) return
    setLyuxApps((prev) => prev.map((a) => (a.id === id ? { ...a, enabled: !a.enabled } : a)))
  }

  const toggleKioskFlag = (key) => {
    if (!canManage) return
    setKioskRestrictions((prev) => ({ ...prev, [key]: !prev[key] }))
  }

  const handleSaveDesktopPolicy = async () => {
    setSaving(true)
    try {
      await api.updateDesktopPolicy({
        login_theme: loginTheme,
        login_theme_policy: loginThemePolicy,
        desktop_theme: desktopTheme,
        desktop_theme_policy: desktopThemeMode === 'preset_list' ? 'unlocked' : 'locked',
        desktop_theme_mode: desktopThemeMode,
        wallpaper,
        taskbar_position: taskbarPosition,
        welcome_app: welcomeApp,
        lyux_apps: lyuxApps,
        taskbar_apps: taskbarApps,
        desktop_icons: desktopIcons,
        web_shortcuts: webShortcuts,
        kiosk_restrictions: kioskRestrictions,
      })
      notify('Politique visuelle, bureau et restrictions KDE enregistrée.', 'success')
      loadProfiles()
    } catch (err) {
      notify(err.message || 'Erreur lors de la sauvegarde.', 'danger')
    } finally {
      setSaving(false)
    }
  }

  const addUniqueApp = (list, setter, value, clearSetter) => {
    const clean = value.trim()
    if (!clean) return
    if (!list.includes(clean)) {
      setter([...list, clean])
    }
    if (clearSetter) clearSetter('')
  }

  const existingThemeIds = useMemo(
    () => new Set(themesCatalog.map((t) => t.id)),
    [themesCatalog],
  )

  const handleToggleThemeAllowed = async (t) => {
    try {
      await api.updateTheme(t.id, { allowed_for_users: t.allowed_for_users === false })
      loadProfiles()
    } catch (err) {
      notify(err.message || 'Erreur lors de la mise à jour.', 'danger')
    }
  }

  const handleDeleteTheme = async (t) => {
    try {
      await api.deleteTheme(t.id)
      notify(`Thème « ${t.name} » retiré du catalogue.`, 'info')
      loadProfiles()
    } catch (err) {
      notify(err.message || 'Erreur lors de la suppression.', 'danger')
    }
  }

  return (
    <>
      <div className="profils-header-bar">
        <Tabs tabs={TABS} active={tab} onChange={setTab} />
        {tab !== 'profiles' && canManage && (
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {tab === 'visual' && (
              <Button
                icon="plus"
                onClick={() => {
                  setEditingTheme(null)
                  setThemeStoreOpen(true)
                }}
              >
                Boutique / Ajouter un thème
              </Button>
            )}
            <Button variant="primary" icon="save" disabled={saving} onClick={handleSaveDesktopPolicy}>
              {saving ? 'Enregistrement…' : 'Enregistrer la politique'}
            </Button>
          </div>
        )}
      </div>

      {tab === 'visual' && (
        <div className="stacked">
          <div className="grid-1-1">
            <Card
              title="Écran de connexion"
              subtitle="Apparence affichée avant l’ouverture de session utilisateur"
            >
              <div className="form-stack">
                <div className="theme-preview-row">
                  <span
                    className="theme-swatch-dot"
                    style={{ background: THEME_SWATCHES[loginTheme] || '#0369a1' }}
                  />
                  <div style={{ flex: 1 }}>
                    <FormField label="Thème de connexion">
                      <Select
                        value={loginTheme}
                        onChange={setLoginTheme}
                        options={availableLoginThemes.map((t) => ({ value: t.id, label: t.name }))}
                        disabled={!canManage}
                      />
                    </FormField>
                  </div>
                </div>

                <div className="policy-mode-pills">
                  <Button
                    size="sm"
                    variant={loginThemePolicy === 'locked' ? 'primary' : 'default'}
                    icon="lock"
                    disabled={!canManage}
                    onClick={() => setLoginThemePolicy('locked')}
                  >
                    Obliger ce thème
                  </Button>
                  <Button
                    size="sm"
                    variant={loginThemePolicy === 'unlocked' ? 'primary' : 'default'}
                    icon="unlock"
                    disabled={!canManage}
                    onClick={() => setLoginThemePolicy('unlocked')}
                  >
                    Par défaut (modifiable)
                  </Button>
                </div>
                <small className="muted">
                  {loginThemePolicy === 'locked'
                    ? 'Verrouillé : seul ce thème est utilisé sur l’écran de connexion.'
                    : 'Libre : appliqué par défaut mais modifiable côté configuration.'}
                </small>
              </div>
            </Card>

            <Card
              title="Thème du bureau KDE"
              subtitle="Style visuel global (Orchis, WhiteSur, LyuX, Breeze)"
            >
              <div className="form-stack">
                <div className="theme-preview-row">
                  <span
                    className="theme-swatch-dot"
                    style={{ background: THEME_SWATCHES[desktopTheme] || '#0284c7' }}
                  />
                  <div style={{ flex: 1 }}>
                    <FormField label="Thème du bureau">
                      <Select
                        value={desktopTheme}
                        onChange={setDesktopTheme}
                        options={themes.length > 0 ? themes.map((t) => ({ value: t.id, label: t.name })) : [{ value: desktopTheme, label: desktopTheme }]}
                        disabled={!canManage}
                      />
                    </FormField>
                  </div>
                </div>

                <div className="policy-mode-pills">
                  <Button
                    size="sm"
                    variant={desktopThemeMode === 'forced' ? 'primary' : 'default'}
                    icon="lock"
                    disabled={!canManage}
                    onClick={() => {
                      setDesktopThemeMode('forced')
                      setDesktopThemePolicy('locked')
                    }}
                  >
                    Thème unique forcé
                  </Button>
                  <Button
                    size="sm"
                    variant={desktopThemeMode === 'preset_list' ? 'primary' : 'default'}
                    icon="layers"
                    disabled={!canManage}
                    onClick={() => {
                      setDesktopThemeMode('preset_list')
                      setDesktopThemePolicy('unlocked')
                    }}
                  >
                    Choix préinstallé limité
                  </Button>
                </div>
                <small className="muted">
                  {desktopThemeMode === 'forced'
                    ? 'Forcé pour tous : tout le monde reçoit ce thème, aucune modification possible.'
                    : 'Choix limité : l’utilisateur peut choisir uniquement parmi les thèmes autorisés dans le catalogue ci-dessous, sans ajout ni téléchargement.'}
                </small>
              </div>
            </Card>
          </div>

          <Card
            title="Fond d’écran par défaut"
            subtitle="Choisissez un fond intégré ou importez une image du lycée"
          >
            <div className="form-stack">
              <div className="wallpaper-preset-grid">
                {WALLPAPER_PRESETS.map((wp) => {
                  const active = !wallpaper.url && wallpaper.preset === wp.id
                  return (
                    <button
                      key={wp.id}
                      type="button"
                      className={`wallpaper-preset-btn ${active ? 'active' : ''}`}
                      disabled={!canManage}
                      onClick={() => setWallpaper((prev) => ({ ...prev, preset: wp.id, url: '' }))}
                    >
                      <span className="wallpaper-preset-swatch" style={{ backgroundImage: wp.gradient }} />
                      <span>{wp.label}</span>
                    </button>
                  )
                })}
              </div>

              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                <input
                  className="input"
                  placeholder="URL d’une image personnalisée (https://... ou /assets/...)"
                  value={wallpaper.url}
                  disabled={!canManage}
                  onChange={(e) => setWallpaper((prev) => ({ ...prev, url: e.target.value }))}
                  style={{ flex: 1, minWidth: 220 }}
                />
                {canManage && (
                  <label className="btn btn-sm" style={{ cursor: 'pointer', margin: 0 }}>
                    Importer une image
                    <input
                      type="file"
                      accept="image/*"
                      style={{ display: 'none' }}
                      onChange={(e) => {
                        const file = e.target.files?.[0]
                        if (!file) return
                        const reader = new FileReader()
                        reader.onload = () => {
                          if (typeof reader.result === 'string') {
                            setWallpaper((prev) => ({ ...prev, url: reader.result }))
                          }
                        }
                        reader.readAsDataURL(file)
                      }}
                    />
                  </label>
                )}
                {wallpaper.url && canManage && (
                  <Button size="sm" onClick={() => setWallpaper((prev) => ({ ...prev, url: '' }))}>
                    Réinitialiser
                  </Button>
                )}
              </div>

              <SettingSwitchRow
                title="Verrouiller le fond d’écran"
                desc="Empêche les utilisateurs de changer l’arrière-plan du bureau."
                checked={wallpaper.locked}
                disabled={!canManage}
                onChange={() => {
                  const next = !wallpaper.locked
                  setWallpaper((prev) => ({ ...prev, locked: next }))
                  setKioskRestrictions((prev) => ({ ...prev, lock_wallpaper: next }))
                }}
              />
            </div>
          </Card>

          <Card
            title="Catalogue des thèmes du lycée (Boutique & Personnalisation)"
            subtitle="Ajoutez des thèmes depuis KDE Store, autorisez-les pour les utilisateurs ou appliquez-les par défaut"
          >
            <div className="kiosk-grid">
              {themesCatalog.map((t) => {
                const isActive = (t.kind === 'login' ? loginTheme : desktopTheme) === t.id
                return (
                  <div key={t.id} className="setting-switch-row" style={{ alignItems: 'center' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
                      <span
                        className="theme-swatch-dot"
                        style={{ background: t.swatch || THEME_SWATCHES[t.id] || '#0284c7' }}
                      />
                      <div className="setting-switch-info">
                        <span className="setting-switch-title">
                          {t.name} {isActive && <Badge tone="brand">Actif</Badge>}
                        </span>
                        <span className="setting-switch-desc">
                          {t.kind === 'login' ? 'Connexion SDDM' : 'Bureau KDE'} · {t.source || 'Intégré'}
                          {t.allowed_for_users === false ? ' · Masqué aux utilisateurs' : ' · Autorisé aux utilisateurs'}
                        </span>
                      </div>
                    </div>
                    {canManage && (
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                        <Button
                          size="sm"
                          variant={isActive ? 'primary' : 'default'}
                          onClick={() => (t.kind === 'login' ? setLoginTheme(t.id) : setDesktopTheme(t.id))}
                        >
                          {isActive ? 'Sélectionné' : 'Utiliser'}
                        </Button>
                        <Toggle
                          checked={t.allowed_for_users !== false}
                          onChange={() => handleToggleThemeAllowed(t)}
                          label={`Autoriser ${t.name}`}
                        />
                        <IconButton
                          icon="pencil"
                          label={`Modifier ${t.name}`}
                          onClick={() => {
                            setEditingTheme(t)
                            setThemeStoreOpen(true)
                          }}
                        />
                        {!t.builtin && (
                          <IconButton
                            icon="trash"
                            label={`Supprimer ${t.name}`}
                            onClick={() => handleDeleteTheme(t)}
                          />
                        )}
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          </Card>

          <Card
            title="Accès aux paramètres système KDE"
            subtitle="Choisissez rôle par rôle quels modules de Configuration du système KDE sont accessibles ou bloqués"
          >
            <div className="setting-switch-row">
              <div className="setting-switch-info">
                <span className="setting-switch-title">Droits d’accès aux paramètres KDE (Élève, Professeur, Vie scolaire, Technicien)</span>
                <span className="setting-switch-desc">
                  La configuration détaillée par catégorie KDE (Apparence, Réseau, Utilisateurs, Écrans, Terminal…) est gérée dans la page dédiée.
                </span>
              </div>
              {navigate && (
                <Button variant="primary" icon="shield" onClick={() => navigate('parametres-kde')}>
                  Ouvrir Paramètres KDE
                </Button>
              )}
            </div>
          </Card>
        </div>
      )}

      {tab === 'desktop' && (
        <div className="stacked">
          <Card
            title="Aperçu en direct du bureau"
            subtitle="Prévisualisation du fond d’écran, de la barre des tâches, des icônes et du script de bienvenue"
          >
            <DesktopPreview
              desktopTheme={desktopTheme}
              desktopThemeMode={desktopThemeMode}
              allowedThemesCount={themesCatalog.filter((t) => t.kind !== 'login' && t.allowed_for_users !== false).length}
              wallpaper={wallpaper}
              taskbarPosition={taskbarPosition}
              taskbarLocked={Boolean(kioskRestrictions.lock_panels)}
              taskbarApps={taskbarApps}
              desktopIcons={desktopIcons}
              webShortcuts={webShortcuts}
              welcomeMode={welcomeApp.mode}
              welcomeLabel={
                welcomeApp.mode === 'custom'
                  ? (welcomeApp.custom_apps.find((a) => a.id === welcomeApp.active_custom_id)?.name || 'Application personnalisée')
                  : 'Bienvenue sur LyuX'
              }
            />

            <div className="desktop-position-bar">
              <span className="info-label">Position de la barre des tâches :</span>
              <div className="policy-mode-pills">
                {[
                  { id: 'bottom', label: 'Bas' },
                  { id: 'top', label: 'Haut' },
                  { id: 'left', label: 'Gauche' },
                  { id: 'right', label: 'Droite' },
                ].map((pos) => (
                  <Button
                    key={pos.id}
                    size="sm"
                    variant={taskbarPosition === pos.id ? 'primary' : 'default'}
                    disabled={!canManage}
                    onClick={() => setTaskbarPosition(pos.id)}
                  >
                    {pos.label}
                  </Button>
                ))}
              </div>
              <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 8 }}>
                <span className="muted" style={{ fontSize: 12 }}>Verrouiller la barre</span>
                <Toggle
                  checked={Boolean(kioskRestrictions.lock_panels)}
                  onChange={() => toggleKioskFlag('lock_panels')}
                  label="Verrouiller la barre des tâches"
                  disabled={!canManage}
                />
              </div>
            </div>
          </Card>

          <div className="grid-1-1">
            <Card
              title="Barre des tâches par défaut"
              subtitle="Aucune par défaut — sélection uniquement parmi les applications connues sur les PC"
            >
              <div className="form-stack">
                <div className="chip-list">
                  {taskbarApps.length === 0 ? (
                    <span className="muted" style={{ fontSize: 12 }}>Aucune application épinglée par défaut.</span>
                  ) : (
                    taskbarApps.map((app) => {
                      const info = knownApps.find((k) => k.id === app)
                      return (
                        <span key={app} className="app-chip" title={info ? `${info.label} (${info.source})` : app}>
                          {info?.label || app}
                          {canManage && (
                            <button
                              type="button"
                              className="app-chip-remove"
                              title={`Retirer ${app}`}
                              onClick={() => setTaskbarApps((p) => p.filter((x) => x !== app))}
                            >
                              ×
                            </button>
                          )}
                        </span>
                      )
                    })
                  )}
                </div>
                {canManage && (() => {
                  const availTb = knownApps.filter((k) => !taskbarApps.includes(k.id))
                  return (
                    <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                      <Select
                        value={availTb.some((a) => a.id === newTaskbarApp) ? newTaskbarApp : (availTb[0]?.id || '')}
                        onChange={setNewTaskbarApp}
                        options={availTb.length > 0
                          ? availTb.map((k) => ({ value: k.id, label: `${k.label} — ${k.source}` }))
                          : [{ value: '', label: 'Toutes les applications connues sont déjà ajoutées' }]}
                        disabled={availTb.length === 0}
                      />
                      <Button
                        size="sm"
                        icon="plus"
                        disabled={availTb.length === 0}
                        onClick={() => {
                          const target = availTb.some((a) => a.id === newTaskbarApp) ? newTaskbarApp : availTb[0]?.id
                          if (target) addUniqueApp(taskbarApps, setTaskbarApps, target, setNewTaskbarApp)
                        }}
                      >
                        Ajouter
                      </Button>
                    </div>
                  )
                })()}
              </div>
            </Card>

            <Card
              title="Icônes sur le bureau"
              subtitle="Aucune par défaut — uniquement parmi les applications présentes sur les PC"
            >
              <div className="form-stack">
                <div className="chip-list">
                  {desktopIcons.length === 0 ? (
                    <span className="muted" style={{ fontSize: 12 }}>Aucune icône placée par défaut.</span>
                  ) : (
                    desktopIcons.map((app) => {
                      const info = knownApps.find((k) => k.id === app)
                      return (
                        <span key={app} className="app-chip" title={info ? `${info.label} (${info.source})` : app}>
                          {info?.label || app}
                          {canManage && (
                            <button
                              type="button"
                              className="app-chip-remove"
                              title={`Retirer ${app}`}
                              onClick={() => setDesktopIcons((p) => p.filter((x) => x !== app))}
                            >
                              ×
                            </button>
                          )}
                        </span>
                      )
                    })
                  )}
                </div>
                {canManage && (() => {
                  const availDesk = knownApps.filter((k) => !desktopIcons.includes(k.id))
                  return (
                    <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                      <Select
                        value={availDesk.some((a) => a.id === newDesktopIcon) ? newDesktopIcon : (availDesk[0]?.id || '')}
                        onChange={setNewDesktopIcon}
                        options={availDesk.length > 0
                          ? availDesk.map((k) => ({ value: k.id, label: `${k.label} — ${k.source}` }))
                          : [{ value: '', label: 'Toutes les applications connues sont déjà ajoutées' }]}
                        disabled={availDesk.length === 0}
                      />
                      <Button
                        size="sm"
                        icon="plus"
                        disabled={availDesk.length === 0}
                        onClick={() => {
                          const target = availDesk.some((a) => a.id === newDesktopIcon) ? newDesktopIcon : availDesk[0]?.id
                          if (target) addUniqueApp(desktopIcons, setDesktopIcons, target, setNewDesktopIcon)
                        }}
                      >
                        Ajouter
                      </Button>
                    </div>
                  )
                })()}
              </div>
            </Card>
          </div>

          <div className="grid-1-1">
            <Card
              title="Raccourcis web sur le bureau"
              subtitle="Liens directs vers ENT, Pronote ou ressources du lycée"
            >
              <div className="form-stack">
                {webShortcuts.map((s, idx) => (
                  <div key={idx} className="setting-switch-row">
                    <div className="setting-switch-info">
                      <span className="setting-switch-title">{s.name}</span>
                      <span className="setting-switch-desc">{s.url}</span>
                    </div>
                    {canManage && (
                      <IconButton
                        icon="trash"
                        label={`Retirer ${s.name}`}
                        onClick={() => setWebShortcuts((p) => p.filter((_, i) => i !== idx))}
                      />
                    )}
                  </div>
                ))}
                {canManage && (
                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    <input
                      className="input"
                      placeholder="Nom (ex: Pronote)"
                      value={newShortcutName}
                      onChange={(e) => setNewShortcutName(e.target.value)}
                      style={{ flex: 1, minWidth: 120 }}
                    />
                    <input
                      className="input"
                      placeholder="https://..."
                      value={newShortcutUrl}
                      onChange={(e) => setNewShortcutUrl(e.target.value)}
                      style={{ flex: 2, minWidth: 180 }}
                    />
                    <Button
                      size="sm"
                      icon="plus"
                      onClick={() => {
                        const n = newShortcutName.trim()
                        const u = newShortcutUrl.trim()
                        if (n && (u.startsWith('https://') || u.startsWith('http://'))) {
                          setWebShortcuts((p) => [...p, { name: n, url: u }])
                          setNewShortcutName('')
                          setNewShortcutUrl('')
                        } else {
                          notify('Nom et URL http(s):// requis pour le raccourci.', 'warning')
                        }
                      }}
                    >
                      Ajouter
                    </Button>
                  </div>
                )}
              </div>
            </Card>

            <Card
              title="Application de bienvenue & Modules LyuX"
              subtitle="Choisissez l’application lancée à l’ouverture de session (désactivée par défaut)"
            >
              <div className="form-stack">
                <div className="policy-mode-pills">
                  <Button
                    size="sm"
                    variant={welcomeApp.mode === 'disabled' ? 'primary' : 'default'}
                    disabled={!canManage}
                    onClick={() => setWelcomeApp((prev) => ({ ...prev, mode: 'disabled' }))}
                  >
                    Désactivé (défaut)
                  </Button>
                  <Button
                    size="sm"
                    variant={welcomeApp.mode === 'lyux' ? 'primary' : 'default'}
                    disabled={!canManage}
                    onClick={() => setWelcomeApp((prev) => ({ ...prev, mode: 'lyux' }))}
                  >
                    LyuX Bienvenue (intégré)
                  </Button>
                  <Button
                    size="sm"
                    variant={welcomeApp.mode === 'custom' ? 'primary' : 'default'}
                    disabled={!canManage}
                    onClick={() => setWelcomeApp((prev) => ({ ...prev, mode: 'custom' }))}
                  >
                    Application importée
                  </Button>
                </div>

                {welcomeApp.mode === 'disabled' && (
                  <small className="muted">
                    Aucune fenêtre d’accueil ne sera lancée automatiquement à la connexion des utilisateurs.
                  </small>
                )}

                {welcomeApp.mode === 'lyux' && (
                  <div className="setting-switch-row">
                    <div className="setting-switch-info">
                      <span className="setting-switch-title">Assistant LyuX Bienvenue (PyQt6)</span>
                      <span className="setting-switch-desc">
                        Lance l’application officielle intégrée sur les postes (/opt/lyux/apps/welcome/src/main.py).
                      </span>
                    </div>
                    <Badge tone="brand">Sélectionnée</Badge>
                  </div>
                )}

                {welcomeApp.mode === 'custom' && (
                  <div className="form-stack">
                    {welcomeApp.custom_apps.length === 0 ? (
                      <small className="muted">Aucune application Python importée pour le moment.</small>
                    ) : (
                      welcomeApp.custom_apps.map((ca) => {
                        const isSel = welcomeApp.active_custom_id === ca.id
                        return (
                          <div key={ca.id} className="setting-switch-row">
                            <div className="setting-switch-info">
                              <span className="setting-switch-title">
                                {ca.name} {isSel && <Badge tone="brand">Active</Badge>}
                              </span>
                              <span className="setting-switch-desc">Fichier : {ca.filename}</span>
                            </div>
                            {canManage && (
                              <div style={{ display: 'flex', gap: 6 }}>
                                <Button
                                  size="sm"
                                  variant={isSel ? 'primary' : 'default'}
                                  onClick={() => setWelcomeApp((prev) => ({ ...prev, active_custom_id: ca.id }))}
                                >
                                  {isSel ? 'Sélectionnée' : 'Choisir'}
                                </Button>
                                <IconButton
                                  icon="trash"
                                  label={`Supprimer ${ca.name}`}
                                  onClick={() => setWelcomeApp((prev) => {
                                    const rest = prev.custom_apps.filter((x) => x.id !== ca.id)
                                    const nextId = prev.active_custom_id === ca.id ? (rest[0]?.id || '') : prev.active_custom_id
                                    return { ...prev, custom_apps: rest, active_custom_id: nextId }
                                  })}
                                />
                              </div>
                            )}
                          </div>
                        )
                      })
                    )}

                    {canManage && (
                      <div className="welcome-import-box">
                        <input
                          className="input"
                          placeholder="Nom de l’application (ex: Accueil Lycée)"
                          value={importAppName}
                          onChange={(e) => setImportAppName(e.target.value)}
                        />
                        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                          <label className="btn btn-sm" style={{ cursor: 'pointer', margin: 0 }}>
                            {importAppFile ? `Fichier : ${importAppFile.filename}` : 'Choisir un fichier .py'}
                            <input
                              type="file"
                              accept=".py"
                              style={{ display: 'none' }}
                              onChange={(e) => {
                                const file = e.target.files?.[0]
                                if (!file) return
                                const reader = new FileReader()
                                reader.onload = () => {
                                  if (typeof reader.result === 'string') {
                                    setImportAppFile({ filename: file.name, code: reader.result })
                                    if (!importAppName.trim()) {
                                      setImportAppName(file.name.replace(/\.py$/i, ''))
                                    }
                                  }
                                }
                                reader.readAsText(file)
                              }}
                            />
                          </label>
                          <Button
                            size="sm"
                            variant="primary"
                            icon="plus"
                            disabled={!importAppFile || !importAppName.trim()}
                            onClick={() => {
                              const cleanName = importAppName.trim()
                              if (!cleanName || !importAppFile) return
                              const id = `${cleanName.toLowerCase().replace(/[^a-z0-9]+/g, '-')}-${Date.now().toString(36)}`
                              const newEntry = {
                                id,
                                name: cleanName,
                                filename: importAppFile.filename,
                                code: importAppFile.code,
                              }
                              setWelcomeApp((prev) => ({
                                mode: 'custom',
                                active_custom_id: id,
                                custom_apps: [...prev.custom_apps, newEntry],
                              }))
                              setImportAppName('')
                              setImportAppFile(null)
                              notify(`Application « ${cleanName} » importée et sélectionnée.`, 'success')
                            }}
                          >
                            Importer et sélectionner
                          </Button>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {lyuxApps.filter((a) => a.id !== 'welcome').map((app) => (
                  <SettingSwitchRow
                    key={app.id}
                    title={app.name}
                    desc={`Module client : ${app.id}`}
                    checked={Boolean(app.enabled)}
                    onChange={() => toggleLyuxApp(app.id)}
                    disabled={!canManage}
                  />
                ))}
              </div>
            </Card>
          </div>
        </div>
      )}

      {tab === 'profiles' && (
        <>
          <PageActions>
            {canManage && (
              <Button icon="plus" onClick={() => setShowNewModal(true)}>Nouveau profil</Button>
            )}
            <Button icon="eye" onClick={handlePreview} disabled={!selected}>Prévisualiser l’impact</Button>
            {canManage && selected && SYSTEM_PROFILE_IDS.has(selected.id) && (
              <Button icon="refresh" onClick={handleReset}>Revenir par défaut</Button>
            )}
            {canManage && selected && (
              <Button variant="primary" icon="save" disabled={saving} onClick={handleSave}>
                Publier le profil
              </Button>
            )}
          </PageActions>

          <div className="grid-1-2">
            <Card title="Profils globaux lycée" subtitle={`${profiles.length} profil(s) · valables dans tout l’établissement`}>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {profiles.map((prof) => {
                  const active = prof.id === selectedId
                  const swatch = THEME_SWATCHES[prof.desktop_theme] || '#0284c7'
                  return (
                    <div
                      key={prof.id}
                      role="button"
                      tabIndex={0}
                      onClick={() => setSelectedId(prof.id)}
                      onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setSelectedId(prof.id) } }}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 10,
                        padding: '10px 12px',
                        borderRadius: 6,
                        cursor: 'pointer',
                        border: active ? '1px solid var(--brand)' : '1px solid var(--border)',
                        background: active ? 'rgba(2, 132, 199, 0.08)' : 'transparent',
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
                        <span style={{ width: 12, height: 12, borderRadius: 3, background: swatch, flexShrink: 0, border: '1px solid rgba(0,0,0,.15)' }} />
                        <div style={{ minWidth: 0 }}>
                          <div style={{ fontWeight: 600, fontSize: 13 }}>{prof.name}</div>
                          <small className="muted">{(prof.packages || []).length} paquet(s) · {prof.kiosk_locked ? 'Kiosk' : 'Standard'}</small>
                        </div>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }} onClick={(e) => e.stopPropagation()}>
                        <Badge tone="brand">{SCOPE_LABELS[prof.scope] || prof.scope}</Badge>
                        {canManage && !SYSTEM_PROFILE_IDS.has(prof.id) && (
                          <IconButton icon="trash" label={`Supprimer ${prof.name}`} onClick={() => handleDeleteProfile(prof)} />
                        )}
                      </div>
                    </div>
                  )
                })}
              </div>
            </Card>

            <Card
              title={selected ? `Configuration — ${selected.name}` : 'Sélectionnez un profil'}
              subtitle={selected?.description || 'Catalogue signé uniquement (aucun script ni URL libre)'}
            >
              {selected && (
                <div className="form-stack">
                  <div className="form-grid">
                    <FormField label="Nom affiché">
                      <input value={editName} disabled={!canManage} onChange={(e) => setEditName(e.target.value)} />
                    </FormField>
                    <FormField label="Thème KDE approuvé">
                      <Select
                        value={editTheme}
                        onChange={setEditTheme}
                        options={themes.map((t) => ({ value: t.id, label: t.name }))}
                      />
                    </FormField>
                  </div>

                  <SettingSwitchRow
                    title="Verrouillage Kiosk pour ce profil"
                    desc={editKiosk ? 'Bureau verrouillé (adapté aux profils élèves)' : 'Bureau standard modifiable par l’utilisateur'}
                    checked={editKiosk}
                    onChange={setEditKiosk}
                    disabled={!canManage}
                  />

                  <FormField label={`Applications du catalogue signé (${editPackages.length} sélectionnée(s))`}>
                    <input
                      value={pkgSearch}
                      onChange={(e) => setPkgSearch(e.target.value)}
                      placeholder="Filtrer les paquets (ex. thonny, veyon, gimp)…"
                      style={{ marginBottom: 8 }}
                    />
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                      {filteredPackages.map((pkg) => {
                        const checked = editPackages.includes(pkg)
                        return (
                          <button
                            key={pkg}
                            type="button"
                            disabled={!canManage}
                            onClick={() => togglePackage(pkg)}
                            className={`btn btn-sm ${checked ? 'btn-primary' : ''}`}
                            style={{ fontFamily: 'monospace', fontSize: 12 }}
                          >
                            {checked ? '✓ ' : '+ '}{pkg}
                          </button>
                        )
                      })}
                    </div>
                  </FormField>

                  {preview && (
                    <div className="note-box" style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 4 }}>
                      <strong>Portée estimée : {preview.scope_label}</strong>
                      <span>
                        {preview.affected_count} cible(s) · Thème : <code>{preview.desktop_theme}</code> · {preview.packages.length} paquet(s) · {preview.kiosk_locked ? 'Kiosk verrouillé' : 'Standard'}
                      </span>
                    </div>
                  )}

                  {canManage && machines.length > 0 && (
                    <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 10, paddingTop: 10, borderTop: '1px solid var(--border)' }}>
                      <span style={{ fontSize: 12, fontWeight: 600 }}>Test pilote :</span>
                      <Select
                        value={pilotTarget}
                        onChange={setPilotTarget}
                        options={machines.map((m) => ({ value: m.hostname, label: `${m.hostname} (${m.ip || '—'})` }))}
                      />
                      <Button size="sm" icon="monitor" onClick={handlePilot}>Appliquer sur ce poste pilote</Button>
                    </div>
                  )}
                </div>
              )}
            </Card>
          </div>

          <div className="grid-1-1" style={{ marginTop: 16 }}>
            <Card title="Affectations actives" subtitle="Couches : global → établissement → rôle → classe → utilisateur → poste">
              {canManage && selected && (
                <div style={{ display: 'flex', gap: 8, marginBottom: 12, flexWrap: 'wrap', alignItems: 'center' }}>
                  <Select
                    value={assignType}
                    onChange={setAssignType}
                    options={[
                      { value: 'global', label: 'Tout le lycée' },
                      { value: 'role', label: 'Rôle' },
                      { value: 'group', label: 'Classe / Groupe' },
                      { value: 'user', label: 'Utilisateur' },
                      { value: 'machine', label: 'Poste réel' },
                    ]}
                  />
                  <Select
                    value={assignTarget}
                    onChange={setAssignTarget}
                    options={targetOptions.length > 0 ? targetOptions : [{ value: '', label: 'Aucune cible disponible' }]}
                  />
                  <Button size="sm" variant="primary" disabled={!assignTarget} onClick={handleAssign}>Affecter</Button>
                </div>
              )}
              <div className="stacked">
                {assignments.map((a, idx) => (
                  <div className="key-value" key={`${a.target_type}-${a.target_id}-${idx}`}>
                    <span className="key-label">
                      <strong>{SCOPE_LABELS[a.target_type] || a.target_type}</strong> · {a.target_id}
                    </span>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <Badge tone="brand">{a.profile_id}</Badge>
                      {canManage && a.target_type !== 'global' && (
                        <IconButton icon="trash" label="Retirer l’affectation" onClick={() => handleUnassign(a)} />
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </Card>

            <Card title="Journal d’audit des profils" subtitle="Modifications, tests pilotes et restaurations">
              {auditLog.length === 0 ? (
                <p className="muted">Aucune modification enregistrée dans cette session.</p>
              ) : (
                <div className="stacked">
                  {auditLog.slice(0, 10).map((entry, idx) => (
                    <div className="key-value" key={`${entry.timestamp}-${idx}`}>
                      <span className="key-label">{entry.timestamp} · {entry.actor} · <strong>{entry.profile_id}</strong></span>
                      <span className="mono">{entry.detail}</span>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>

          <Modal
            open={showNewModal}
            title="Créer un profil global"
            onClose={() => setShowNewModal(false)}
            footer={
              <>
                <Button onClick={() => setShowNewModal(false)}>Annuler</Button>
                <Button variant="primary" icon="check" onClick={handleCreateProfile}>Créer le profil</Button>
              </>
            }
          >
            <div className="form-stack">
              <FormField label="Identifiant technique" hint="Lettres minuscules, chiffres et tirets (ex. labo-svt)">
                <input value={newId} onChange={(e) => setNewId(e.target.value)} placeholder="Ex. labo-svt" />
              </FormField>
              <FormField label="Nom du profil">
                <input value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Ex. Laboratoire SVT" />
              </FormField>
              <FormField label="Portée par défaut">
                <Select
                  value={newScope}
                  onChange={setNewScope}
                  options={[
                    { value: 'group', label: 'Classe / Groupe' },
                    { value: 'role', label: 'Rôle' },
                    { value: 'user', label: 'Utilisateur' },
                    { value: 'machine', label: 'Poste spécifique' },
                  ]}
                />
              </FormField>
              <FormField label="Description">
                <textarea rows={2} value={newDesc} onChange={(e) => setNewDesc(e.target.value)} placeholder="Usage pédagogique ou technique…" />
              </FormField>
            </div>
          </Modal>
        </>
      )}
      <ThemeStoreModal
        open={themeStoreOpen}
        onClose={() => {
          setThemeStoreOpen(false)
          setEditingTheme(null)
        }}
        existingIds={existingThemeIds}
        editingTheme={editingTheme}
        onSaved={loadProfiles}
        notify={notify}
      />
    </>
  )
}
