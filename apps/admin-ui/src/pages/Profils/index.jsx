import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { Button, Tabs } from '../../components.jsx'
import { api } from '../../api/client.js'
import ThemeStoreModal from './ThemeStoreModal.jsx'
import VisualIdentityTab from './components/VisualIdentityTab.jsx'
import DesktopDefaultsTab from './components/DesktopDefaultsTab.jsx'
import ProfilesHierarchyTab from './components/ProfilesHierarchyTab.jsx'
import { TABS } from './constants.js'
import './Profils.css'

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

      {tab === 'visual' && <VisualIdentityTab availableLoginThemes={availableLoginThemes} canManage={canManage} desktopTheme={desktopTheme} desktopThemeMode={desktopThemeMode} handleDeleteTheme={handleDeleteTheme} handleToggleThemeAllowed={handleToggleThemeAllowed} loginTheme={loginTheme} loginThemePolicy={loginThemePolicy} navigate={navigate} setDesktopTheme={setDesktopTheme} setDesktopThemeMode={setDesktopThemeMode} setDesktopThemePolicy={setDesktopThemePolicy} setEditingTheme={setEditingTheme} setKioskRestrictions={setKioskRestrictions} setLoginTheme={setLoginTheme} setLoginThemePolicy={setLoginThemePolicy} setThemeStoreOpen={setThemeStoreOpen} setWallpaper={setWallpaper} themes={themes} themesCatalog={themesCatalog} wallpaper={wallpaper} />}
      {tab === 'desktop' && <DesktopDefaultsTab addUniqueApp={addUniqueApp} canManage={canManage} desktopIcons={desktopIcons} desktopTheme={desktopTheme} desktopThemeMode={desktopThemeMode} importAppFile={importAppFile} importAppName={importAppName} kioskRestrictions={kioskRestrictions} knownApps={knownApps} lyuxApps={lyuxApps} newDesktopIcon={newDesktopIcon} newShortcutName={newShortcutName} newShortcutUrl={newShortcutUrl} newTaskbarApp={newTaskbarApp} notify={notify} setDesktopIcons={setDesktopIcons} setImportAppFile={setImportAppFile} setImportAppName={setImportAppName} setNewDesktopIcon={setNewDesktopIcon} setNewShortcutName={setNewShortcutName} setNewShortcutUrl={setNewShortcutUrl} setNewTaskbarApp={setNewTaskbarApp} setTaskbarApps={setTaskbarApps} setTaskbarPosition={setTaskbarPosition} setWebShortcuts={setWebShortcuts} setWelcomeApp={setWelcomeApp} taskbarApps={taskbarApps} taskbarPosition={taskbarPosition} themesCatalog={themesCatalog} toggleKioskFlag={toggleKioskFlag} toggleLyuxApp={toggleLyuxApp} wallpaper={wallpaper} webShortcuts={webShortcuts} welcomeApp={welcomeApp} />}
      {tab === 'profiles' && <ProfilesHierarchyTab assignTarget={assignTarget} assignType={assignType} assignments={assignments} auditLog={auditLog} canManage={canManage} editKiosk={editKiosk} editName={editName} editPackages={editPackages} editTheme={editTheme} filteredPackages={filteredPackages} handleAssign={handleAssign} handleCreateProfile={handleCreateProfile} handleDeleteProfile={handleDeleteProfile} handlePilot={handlePilot} handlePreview={handlePreview} handleReset={handleReset} handleSave={handleSave} handleUnassign={handleUnassign} machines={machines} newDesc={newDesc} newId={newId} newName={newName} newScope={newScope} pilotTarget={pilotTarget} pkgSearch={pkgSearch} preview={preview} profiles={profiles} saving={saving} selected={selected} selectedId={selectedId} setAssignTarget={setAssignTarget} setAssignType={setAssignType} setEditKiosk={setEditKiosk} setEditName={setEditName} setEditTheme={setEditTheme} setNewDesc={setNewDesc} setNewId={setNewId} setNewName={setNewName} setNewScope={setNewScope} setPilotTarget={setPilotTarget} setPkgSearch={setPkgSearch} setSelectedId={setSelectedId} setShowNewModal={setShowNewModal} showNewModal={showNewModal} targetOptions={targetOptions} themes={themes} togglePackage={togglePackage} />}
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
