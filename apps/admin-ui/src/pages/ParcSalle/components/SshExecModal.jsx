import React, { useState } from 'react'
import { Badge, Button, Modal } from '../../../components.jsx'
import { api } from '../../../api/client.js'

const QUICK_COMMANDS = [
  { label: 'Uptime', cmd: 'uptime' },
  { label: 'Sync NSS / paquets', cmd: 'sudo /usr/bin/python3 /opt/lyux/apps/enrollment/src/nss_user_sync.py' },
  { label: 'APT Update', cmd: 'sudo /usr/bin/apt-get update' },
  { label: 'Redémarrer', cmd: 'sudo /sbin/reboot' },
  { label: 'Éteindre', cmd: 'sudo /sbin/shutdown -h now' },
]

export default function SshExecModal({ open, onClose, room, machines, currentUser, notify }) {
  const [targetMode, setTargetMode] = useState('room') // 'room' | 'single'
  const [selectedHost, setSelectedHost] = useState('')
  const [command, setCommand] = useState('uptime')
  const [running, setRunning] = useState(false)
  const [results, setResults] = useState([])

  const actorName = currentUser?.username || 'admin'
  const actorRole = currentUser?.is_supreme ? 'Suprême' : (currentUser?.effective_role || 'admin')
  const sshReadyCount = machines.filter((m) => m.ssh_enabled).length

  const handleExec = async (event) => {
    event?.preventDefault()
    const cleanCmd = command.trim()
    if (!cleanCmd) return
    if (targetMode === 'single' && !selectedHost) {
      notify('Sélectionnez un poste cible.', 'warning')
      return
    }
    setRunning(true)
    setResults([])
    try {
      const payload = targetMode === 'single'
        ? { hostnames: [selectedHost], command: cleanCmd }
        : { room_id: room?.id, command: cleanCmd }
      const data = await api.execSshCommand(payload)
      setResults(Array.isArray(data?.results) ? data.results : [])
      const okCount = (data?.results || []).filter((r) => r.ok).length
      notify(`Commande exécutée (${okCount}/${(data?.results || []).length} postes OK).`, okCount > 0 ? 'success' : 'warning')
    } catch (err) {
      notify(err.message || 'Erreur lors de l’exécution SSH.', 'danger')
    } finally {
      setRunning(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={`Administration SSH — Salle ${room?.id || ''}`}
      subtitle={`Certificat éphémère (60s) signé pour : ${actorName} (${actorRole})`}
      width="720px"
      footer={
        <>
          <Button onClick={onClose}>Fermer</Button>
          <Button variant="primary" icon="zap" disabled={running || !command.trim()} onClick={handleExec}>
            {running ? 'Exécution…' : 'Exécuter'}
          </Button>
        </>
      }
    >
      <form onSubmit={handleExec} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
          <Badge tone={sshReadyCount > 0 ? 'success' : 'warning'} dot>
            {sshReadyCount}/{machines.length} poste(s) avec SSH CA activé
          </Badge>
          <select
            className="input"
            value={targetMode}
            onChange={(e) => {
              setTargetMode(e.target.value)
              if (e.target.value === 'single' && !selectedHost && machines[0]) {
                setSelectedHost(machines[0].hostname)
              }
            }}
          >
            <option value="room">Toute la salle ({machines.length} postes)</option>
            <option value="single">Un poste précis</option>
          </select>
          {targetMode === 'single' && (
            <select
              className="input"
              value={selectedHost}
              onChange={(e) => setSelectedHost(e.target.value)}
            >
              {machines.map((m) => (
                <option key={m.hostname} value={m.hostname}>
                  {m.hostname} ({m.ip || 'sans IP'})
                </option>
              ))}
            </select>
          )}
        </div>

        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          {QUICK_COMMANDS.map((q) => (
            <Button key={q.label} size="sm" onClick={() => setCommand(q.cmd)}>
              {q.label}
            </Button>
          ))}
        </div>

        <input
          type="text"
          className="input"
          value={command}
          onChange={(e) => setCommand(e.target.value)}
          placeholder="Commande shell à exécuter sur les postes..."
          style={{ fontFamily: 'monospace' }}
        />

        {results.length > 0 && (
          <div style={{ maxHeight: 280, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 8 }}>
            {results.map((r) => (
              <div
                key={r.hostname}
                style={{
                  border: '1px solid var(--border, #e2e8f0)',
                  borderRadius: 8,
                  padding: '8px 12px',
                  fontSize: 12,
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                  <strong>{r.hostname} <span className="muted">({r.ip || '—'})</span></strong>
                  <Badge tone={r.ok ? 'success' : 'danger'}>
                    {r.ok ? `OK (${r.duration_ms}ms)` : `Erreur (${r.exit_code})`}
                  </Badge>
                </div>
                {(r.stdout || r.stderr) && (
                  <pre style={{ margin: 0, whiteSpace: 'pre-wrap', fontSize: 11, opacity: 0.9 }}>
                    {[r.stdout, r.stderr].filter(Boolean).join('\n')}
                  </pre>
                )}
              </div>
            ))}
          </div>
        )}
      </form>
    </Modal>
  )
}
