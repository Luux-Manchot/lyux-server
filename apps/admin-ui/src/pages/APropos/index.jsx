import React from 'react'
import { Badge, Card, KeyValue } from '../../components.jsx'
import { Icon } from '../../icons.jsx'

export default function APropos() {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <Card
        title="LyuX Server — Opération Manchot"
        subtitle="Console d'administration centralisée pour établissements scolaires"
        actions={<Badge tone="brand">FlowCreativeStudio</Badge>}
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
        <Card title="Auteur & Studio" subtitle="Conception et développement">
          <div className="stacked">
            <KeyValue label="Créé par" value="FlowCreativeStudio" />
            <KeyValue label="Contact" value="contact@flowcrea.fr" mono />
            <KeyValue label="Projet" value="Opération Manchot (LyuX)" />
          </div>
        </Card>

        <Card title="Architecture technique" subtitle="Composants principaux">
          <div className="stacked">
            <KeyValue label="Interface d'administration" value="React + Vite" />
            <KeyValue label="API & Contrôle" value="FastAPI + SQLAlchemy" />
            <KeyValue label="Postes clients" value="Debian 13 Trixie · KDE Plasma" />
          </div>
        </Card>
      </div>
    </div>
  )
}
