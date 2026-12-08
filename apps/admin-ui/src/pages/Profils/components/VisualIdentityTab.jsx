import React from 'react'
import { Badge, Button, Card, FormField, IconButton, Select, Toggle } from '../../../components.jsx'
import { THEME_SWATCHES } from '../constants.js'

export default function VisualIdentityTab({ availableLoginThemes, canManage, desktopTheme, desktopThemeMode, handleDeleteTheme, handleToggleThemeAllowed, loginTheme, loginThemePolicy, navigate, setDesktopTheme, setDesktopThemeMode, setDesktopThemePolicy, setEditingTheme, setKioskRestrictions, setLoginTheme, setLoginThemePolicy, setThemeStoreOpen, setWallpaper, themes, themesCatalog, wallpaper }) {
  return (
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
  )
}
