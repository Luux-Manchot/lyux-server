import React from 'react'
import { Badge, Button, Card, FormField, Select, Toggle } from '../../../components.jsx'
import { api } from '../../../api/client.js'
import DesktopPreview, { WALLPAPER_PRESETS } from './DesktopPreview.jsx'
import SettingSwitchRow from './SettingSwitchRow.jsx'
import { KIOSK_ITEMS } from '../constants.js'

export default function DesktopDefaultsTab({ addUniqueApp, canManage, desktopIcons, desktopTheme, desktopThemeMode, importAppFile, importAppName, kioskRestrictions, knownApps, lyuxApps, newDesktopIcon, newShortcutName, newShortcutUrl, newTaskbarApp, notify, setDesktopIcons, setImportAppFile, setImportAppName, setNewDesktopIcon, setNewShortcutName, setNewShortcutUrl, setNewTaskbarApp, setTaskbarApps, setTaskbarPosition, setWebShortcuts, setWelcomeApp, taskbarApps, taskbarPosition, themesCatalog, toggleKioskFlag, toggleLyuxApp, wallpaper, webShortcuts, welcomeApp }) {
  return (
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
  )
}
