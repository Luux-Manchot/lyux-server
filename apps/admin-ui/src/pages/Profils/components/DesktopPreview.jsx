import React from 'react'
import { Badge } from '../../../components.jsx'
import { Icon } from '../../../icons.jsx'

export const WALLPAPER_PRESETS = [
  {
    id: 'lyux-ocean',
    label: 'Océan LyuX',
    gradient: 'linear-gradient(135deg, #0369a1 0%, #0284c7 45%, #38bdf8 100%)',
  },
  {
    id: 'lyux-slate',
    label: 'Ardoise Sombre',
    gradient: 'linear-gradient(135deg, #0f172a 0%, #1e293b 55%, #334155 100%)',
  },
  {
    id: 'lyux-campus',
    label: 'Campus Clair',
    gradient: 'linear-gradient(135deg, #0ea5e9 0%, #6366f1 55%, #a855f7 100%)',
  },
  {
    id: 'lyux-forest',
    label: 'Émeraude',
    gradient: 'linear-gradient(135deg, #065f46 0%, #059669 50%, #34d399 100%)',
  },
]

const APP_SHORT_LABELS = {
  'firefox-esr': { label: 'Firefox', icon: 'globe', color: '#ea580c' },
  dolphin: { label: 'Fichiers', icon: 'folder', color: '#0284c7' },
  konsole: { label: 'Konsole', icon: 'terminal', color: '#334155' },
  'libreoffice-writer': { label: 'Writer', icon: 'fileText', color: '#2563eb' },
  'org.kde.kate': { label: 'Kate', icon: 'edit', color: '#4f46e5' },
  vlc: { label: 'VLC', icon: 'play', color: '#d97706' },
}

function appMeta(appId) {
  if (APP_SHORT_LABELS[appId]) return APP_SHORT_LABELS[appId]
  const clean = String(appId || '').split('.').pop() || appId
  return { label: clean.slice(0, 12), icon: 'package', color: '#475569' }
}

export default function DesktopPreview({
  desktopTheme = 'lyux-ocean',
  desktopThemeMode = 'forced',
  allowedThemesCount = 1,
  wallpaper = { preset: 'lyux-ocean', url: '', locked: true },
  taskbarPosition = 'bottom',
  taskbarLocked = true,
  taskbarApps = [],
  desktopIcons = [],
  webShortcuts = [],
  welcomeMode = 'disabled',
  welcomeLabel = 'Bienvenue sur LyuX',
}) {
  const isDarkTheme = String(desktopTheme).toLowerCase().includes('dark')
  const presetObj = WALLPAPER_PRESETS.find((w) => w.id === wallpaper?.preset) || WALLPAPER_PRESETS[0]
  const bgStyle = wallpaper?.url
    ? { backgroundImage: `url(${wallpaper.url})`, backgroundSize: 'cover', backgroundPosition: 'center' }
    : { backgroundImage: presetObj.gradient }

  const isVertical = taskbarPosition === 'left' || taskbarPosition === 'right'

  return (
    <div className="desktop-preview-wrap">
      <div className="desktop-preview-meta">
        <Badge tone="brand">
          {desktopThemeMode === 'forced'
            ? `Thème forcé : ${desktopTheme}`
            : `Choix limité (${allowedThemesCount} thème${allowedThemesCount > 1 ? 's' : ''})`}
        </Badge>
        <Badge tone={wallpaper?.locked ? 'neutral' : 'info'}>
          {wallpaper?.locked ? 'Fond verrouillé' : 'Fond modifiable'}
        </Badge>
        <Badge tone={taskbarLocked ? 'neutral' : 'info'}>
          Barre : {{ bottom: 'Bas', top: 'Haut', left: 'Gauche', right: 'Droite' }[taskbarPosition]}
        </Badge>
      </div>

      <div
        className={`desktop-preview-screen pos-${taskbarPosition} ${isDarkTheme ? 'theme-dark' : 'theme-light'}`}
        style={bgStyle}
      >
        <div className="desktop-preview-workspace">
          <div className="desktop-preview-icons">
            {desktopIcons.map((appId) => {
              const m = appMeta(appId)
              return (
                <div className="preview-icon-item" key={`desk-${appId}`} title={appId}>
                  <span className="preview-icon-glyph" style={{ background: m.color }}>
                    <Icon name={m.icon} size={13} />
                  </span>
                  <span>{m.label}</span>
                </div>
              )
            })}
            {webShortcuts.map((sc, idx) => (
              <div className="preview-icon-item" key={`web-${idx}`} title={sc.url}>
                <span className="preview-icon-glyph" style={{ background: '#0284c7' }}>
                  <Icon name="globe" size={13} />
                </span>
                <span>{sc.name}</span>
              </div>
            ))}
          </div>

          {welcomeMode !== 'disabled' && (
            <div className="preview-welcome-window">
              <div className="preview-welcome-bar">
                <span>{welcomeLabel || 'Bienvenue sur LyuX'}</span>
                <span className="preview-welcome-dots"><i /><i /><i /></span>
              </div>
              <div className="preview-welcome-body">
                <strong>Bonjour !</strong>
                <small>
                  {welcomeMode === 'custom'
                    ? 'Application Python personnalisée lancée à la connexion.'
                    : 'Assistant LyuX lancé à l’ouverture de session.'}
                </small>
              </div>
            </div>
          )}
        </div>

        <div className={`preview-taskbar ${isVertical ? 'vertical' : 'horizontal'}`}>
          <div className="preview-start-btn" title="Menu Applications">
            <Icon name="grid" size={12} />
          </div>
          <div className="preview-taskbar-apps">
            {taskbarApps.map((appId) => {
              const m = appMeta(appId)
              return (
                <div className="preview-taskbar-app" key={`tb-${appId}`} title={appId}>
                  <span className="preview-tb-dot" style={{ background: m.color }} />
                  {!isVertical && <span>{m.label}</span>}
                </div>
              )
            })}
          </div>
          <div className="preview-tray">
            <span>21:00</span>
          </div>
        </div>
      </div>
    </div>
  )
}
