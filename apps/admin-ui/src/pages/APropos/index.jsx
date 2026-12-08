import React, { useEffect, useState } from 'react'
import { api } from '../../api/client.js'
import { Badge, Card, KeyValue } from '../../components.jsx'

export default function APropos() {
  const [health, setHealth] = useState(null)
  const [settings, setSettings] = useState(null)
  const [serverUpdate, setServerUpdate] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    Promise.allSettled([
      api.getHealth(),
      api.getSettings(),
      api.getServerUpdateStatus(),
    ]).then(([hRes, sRes, uRes]) => {
      if (!active) return
      if (hRes.status === 'fulfilled') setHealth(hRes.value)
      else setError(hRes.reason?.message || 'API indisponible')
      if (sRes.status === 'fulfilled') setSettings(sRes.value)
      if (uRes.status === 'fulfilled') setServerUpdate(uRes.value)
    })
    return () => {
      active = false
    }
  }, [])

  const apiStatus = health?.status === 'ok' ? 'Opérationnelle' : (error || 'Chargement...')
  const apiVersion = health?.version || '—'
  const lyuxVersion = settings?.lyux_version || '—'
  const lyuxBuild = settings?.lyux_build || '—'
  const updateState = serverUpdate?.status || (settings?.update_available ? 'Mise à jour disponible' : 'À jour')

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <Card
        title="LyuX Server — Opération Manchot"
        subtitle="Console d'administration centralisée pour établissements scolaires"
        actions={<Badge tone={health?.status === 'ok' ? 'success' : 'brand'}>{health?.status === 'ok' ? 'API en ligne' : 'FlowCreativeStudio'}</Badge>}
      >
        <p style={{ margin: '0 0 12px', fontSize: 13.5, lineHeight: 1.6, color: 'var(--text)' }}>
          <strong>LyuX (Opération Manchot)</strong> est une solution libre et souveraine dédiée au déploiement,
          à la sécurisation et à la gestion quotidienne des parcs informatiques scolaires sous Linux
          (Debian &amp; KDE Plasma).
        </p>
        <p style={{ margin: 0, fontSize: 13, lineHeight: 1.6, color: 'var(--text-muted)' }}>
          Son objectif est d'offrir aux équipes techniques et de direction un outil simple, fiable et unifié
          pour piloter les salles et les postes, gérer les comptes et les rôles, diffuser les logiciels
          pédagogiques et appliquer les profils et restrictions KDE sans dépendance propriétaire.
        </p>
      </Card>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: 16 }}>
        <Card title="État en direct du serveur" subtitle="Données issues de /health et /api/v1/system/settings">
          <div className="stacked">
            <KeyValue label="Statut API" value={apiStatus} />
            <KeyValue label="Version API" value={apiVersion} mono />
            <KeyValue label="Version LyuX" value={`${lyuxVersion} (build ${lyuxBuild})`} mono />
            <KeyValue label="État des mises à jour" value={updateState} />
          </div>
        </Card>

        <Card title="Auteur & Architecture" subtitle="Conception et composants">
          <div className="stacked">
            <KeyValue label="Créé par" value="FlowCreativeStudio" />
            <KeyValue label="Contact" value="contact@flowcrea.fr" mono />
            <KeyValue label="Interface d'administration" value="React + Vite (lyux-admin-ui)" />
            <KeyValue label="API & Postes" value="FastAPI + Debian 13 · KDE Plasma" />
          </div>
        </Card>
      </div>
    </div>
  )
}
