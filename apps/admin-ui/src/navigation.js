import Dashboard from './pages/Dashboard/index.jsx'
import Parc from './pages/Parc/index.jsx'
import ParcBatiment from './pages/ParcBatiment/index.jsx'
import ParcSalle from './pages/ParcSalle/index.jsx'

import Paquets from './pages/Paquets/index.jsx'
import Utilisateurs from './pages/Utilisateurs/index.jsx'
import Logiciels from './pages/Logiciels/index.jsx'
import Profils from './pages/Profils/index.jsx'
import Identite from './pages/Identite/index.jsx'
import Integrations from './pages/Integrations/index.jsx'
import Reglages from './pages/Reglages/index.jsx'
import Login from './pages/Login/index.jsx'
import Onboarding from './pages/Onboarding/index.jsx'

// Navigation restructurée : séparation claire entre Parc, Applications/Système et Utilisateurs.
export const NAV_GROUPS = [
  {
    label: "Général",
    items: [{ id: 'dashboard', label: 'Tableau de bord', icon: 'dashboard', perm: 'dashboard.view' }],
  },
  {
    label: 'Parc & Postes',
    items: [
      { id: 'fleet', label: 'Gestion du parc', icon: 'building', perm: 'parc.view' },

    ],
  },
  {
    label: 'Logiciels & Système',
    items: [
      { id: 'profiles', label: 'Profils & Personnalisation', icon: 'sliders', perm: 'profiles.view' },
      { id: 'apps', label: 'Logiciels', icon: 'cube', perm: 'apps.view' },
      { id: 'releases', label: 'Version', icon: 'package', perm: 'releases.view' },
    ],
  },
  {
    label: 'Utilisateurs & Droits',
    items: [
      { id: 'users', label: 'Utilisateurs', icon: 'users', perm: 'users.view' },
      { id: 'roles', label: 'Rôles & Permissions', icon: 'shield', perm: 'roles.view' },
    ],
  },
  {
    label: 'Administration',
    items: [
      { id: 'integrations', label: 'Services & Modules', icon: 'puzzle', perm: 'setup.manage' },
      { id: 'settings', label: 'Paramètres', icon: 'settings', perm: 'setup.manage' },
    ],
  },
]

export const PAGE_PERMS = Object.fromEntries(
  NAV_GROUPS.flatMap((group) => group.items.map((item) => [item.id, item.perm])),
)

export const PAGE_LABELS = Object.fromEntries(
  NAV_GROUPS.flatMap((group) => group.items.map((item) => [item.id, item.label])),
)

// Ignore les accents dans la recherche du menu (« batiment h » trouve « Bâtiment H »).
export const normalize = (value) => value
  .toLowerCase()
  .normalize('NFD')
  .replace(/[\u0300-\u036f]/g, '')

export const PAGES = {
  dashboard: Dashboard,
  fleet: Parc,
  releases: Paquets,
  users: Utilisateurs,
  apps: Logiciels,
  profiles: Profils,
  roles: Identite,
  integrations: Integrations,
  settings: Reglages,
}
