export const SCOPE_LABELS = {
  global: 'Global lycée',
  school: 'Établissement',
  role: 'Rôle',
  group: 'Classe / Groupe',
  user: 'Utilisateur',
  machine: 'Poste spécifique',
}

export const THEME_SWATCHES = {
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

export const SYSTEM_PROFILE_IDS = new Set([
  'global-socle',
  'eleve',
  'enseignant',
  'technicien',
  'nsi',
  'sciences',
  'multimedia',
])

export const TABS = [
  { id: 'visual', label: 'Apparence & Restrictions', icon: 'eye' },
  { id: 'desktop', label: 'Bureau & Applications', icon: 'monitor' },
  { id: 'profiles', label: 'Profils & Affectations', icon: 'layers' },
]

export const KIOSK_ITEMS = [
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
