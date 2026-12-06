import React, { useEffect, useState } from 'react'
import { Badge, Button, Modal } from '../../../components.jsx'
import { api } from '../../../api/client.js'

const QUICK_COMMANDS = [
  { label: 'Uptime', cmd: 'uptime' },
  { label: 'Sync NSS / paquets', cmd: 'sudo /usr/bin/python3 /opt/lyux/apps/enrollment/src/nss_user_sync.py' },
  { label: 'APT Update', cmd: 'sudo /usr/bin/apt-get update' },
  { label: 'Redémarrer', cmd: 'sudo /sbin/reboot' },
  { label: 'Éteindre', cmd: 'sudo /sbin/shutdown -h now' },
]

export default function SshExecModal({ open, onClose, room, machines, initialHost = '', currentUser, notify }) {
  const [targetMode, setTargetMode] = useState('room') // 'room' | 'single'
  const [selectedHost, setSelectedHost] = useState('')
  const [command, setCommand] = useState('uptime')
  const [running, setRunning] = useState(false)
  const [results, setResults] = useState([])

  useEffect(() => {
    if (!open) return
    if (initialHost) {
      setTargetMode('single')
      setSelectedHost(initialHost)
    } else {
      setTargetMode('room')
      setSelectedHost(machines[0]?.hostname || '')
    }
    setResults([])
  }, [open, initialHost, machines])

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
      title={`Console SSH — Salle ${room?.name || room?.id || ''}`}
      subtitle={`Certificat éphémère (60s) signé pour : ${actorName} (${actorRole})`}
      width="760px"
      footer={
        <>
          <Button onClick={onClose}>Fermer</Button>
          <Button variant="primary" icon="zap" disabled={running || !command.trim()} onClick={handleExec}>
            {running ? 'Exécution…' : 'Exécuter'}
          </Button>
        </>
      }
    >
      <form onSubmit={handleExec} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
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
          <div className="ssh-console-box">
            {results.map((r) => (
              <div className="ssh-console-entry" key={r.hostname}>
                <div className="ssh-console-head">
                  <strong>{actorName}@{r.hostname} ({r.ip || '—'})</strong>
                  <Badge tone={r.ok ? 'success' : 'danger'}>
                    {r.ok ? `OK (${r.duration_ms}ms)` : `Erreur (${r.exit_code})`}
                  </Badge>
                </div>
                {(r.stdout || r.stderr) ? (
                  <pre className="ssh-console-pre">
                    {[r.stdout, r.stderr].filter(Boolean).join('\n')}
                  </pre>
                ) : (
                  <pre className="ssh-console-pre" style={{ opacity: 0.6 }}>(aucune sortie)</pre>
                )}
              </div>
            ))}
          </div>
        )}
      </form>
    </Modal>
  )
}
