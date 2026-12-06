import React, { useEffect, useMemo, useRef, useState } from 'react'
import { Button, Card, EmptyState } from '../../components.jsx'
import { Icon } from '../../icons.jsx'
import { api } from '../../api/client.js'
import MachineInfo from './components/MachineInfo.jsx'
import SshExecModal from './components/SshExecModal.jsx'
import '../Parc/Parc.css'
import './ParcSalle.css'

const CELL = 16
const PC_COLS = 6 // 96px
const PC_ROWS = 4 // 64px

function defaultPcPos(idx) {
  const col = idx % 5
  const row = Math.floor(idx / 5)
  return {
    x: 2 + col * 8,
    y: 2 + row * 6,
  }
}

export default function ParcSalle({
  building,
  room,
  notify,
  navigate,
  navigateBuilding,
  currentUser,
  permissions = {},
}) {
  const [machines, setMachines] = useState([])
  const [layout, setLayout] = useState({})
  const [savedLayout, setSavedLayout] = useState({})
  const [editMode, setEditMode] = useState(false)
  const [selectedHost, setSelectedHost] = useState(null)
  const [sshModalOpen, setSshModalOpen] = useState(false)
  const [sshTargetHost, setSshTargetHost] = useState('')
  const [canvasSize, setCanvasSize] = useState({ width: 960, height: 540 })

  const scrollRef = useRef(null)
  const dragRef = useRef(null)

  useEffect(() => {
    const el = scrollRef.current
    if (!el) return undefined
    const updateSize = () => {
      setCanvasSize({
        width: Math.max(480, el.clientWidth),
        height: Math.max(360, el.clientHeight),
      })
    }
    updateSize()
    const obs = new ResizeObserver(updateSize)
    obs.observe(el)
    return () => obs.disconnect()
  }, [])

  useEffect(() => {
    api.getMachines()
      .then((list) => {
        if (Array.isArray(list)) setMachines(list)
      })
      .catch(() => {})
    if (room?.id) {
      api.getMachinesLayout(room.id)
        .then((res) => {
          const next = res?.layout && typeof res.layout === 'object' ? res.layout : {}
          setLayout(next)
          setSavedLayout(next)
        })
        .catch(() => {})
    }
  }, [room?.id])

  const roomMachines = useMemo(
    () => machines.filter((machine) => machine.room === room?.id),
    [machines, room?.id],
  )

  useEffect(() => {
    if (roomMachines.length > 0 && !roomMachines.some((m) => m.hostname === selectedHost)) {
      setSelectedHost(roomMachines[0].hostname)
    }
  }, [roomMachines, selectedHost])

  const cols = Math.max(24, Math.floor(canvasSize.width / CELL))
  const rows = Math.max(16, Math.floor(canvasSize.height / CELL))

  const getPos = (hostname, idx) => {
    const entry = layout[hostname]
    if (entry && typeof entry.x === 'number' && typeof entry.y === 'number') {
      return { x: Math.round(entry.x), y: Math.round(entry.y) }
    }
    return defaultPcPos(idx)
  }

  useEffect(() => {
    const onPointerMove = (e) => {
      const d = dragRef.current
      if (!d) return
      const dx = Math.round((e.clientX - d.startX) / CELL)
      const dy = Math.round((e.clientY - d.startY) / CELL)
      const nx = Math.max(0, Math.min(cols - PC_COLS, d.origin.x + dx))
      const ny = Math.max(0, Math.min(rows - PC_ROWS, d.origin.y + dy))
      setLayout((prev) => ({
        ...prev,
        [d.hostname]: { x: nx, y: ny },
      }))
    }
    const onPointerUp = () => {
      dragRef.current = null
    }
    window.addEventListener('pointermove', onPointerMove)
    window.addEventListener('pointerup', onPointerUp)
    return () => {
      window.removeEventListener('pointermove', onPointerMove)
      window.removeEventListener('pointerup', onPointerUp)
    }
  }, [cols, rows])

  const startDrag = (e, hostname, idx) => {
    if (!editMode) return
    e.stopPropagation()
    e.preventDefault()
    setSelectedHost(hostname)
    dragRef.current = {
      hostname,
      startX: e.clientX,
      startY: e.clientY,
      origin: getPos(hostname, idx),
    }
  }

  const handleSaveLayout = async () => {
    const full = {}
    roomMachines.forEach((m, idx) => {
      full[m.hostname] = getPos(m.hostname, idx)
    })
    try {
      await api.saveMachinesLayout(room.id, full)
      setLayout(full)
      setSavedLayout(full)
      setEditMode(false)
      notify('Disposition des postes enregistrée.', 'success')
    } catch (err) {
      notify(err.message || 'Impossible de sauvegarder le plan de la salle.', 'danger')
    }
  }

  const handleCancelEdit = () => {
    setLayout(savedLayout)
    setEditMode(false)
  }

  const handleSaveMeta = async (hostname, meta) => {
    try {
      const res = await api.updateMachineMeta(hostname, meta)
      const saved = res?.meta || meta
      setMachines((prev) => prev.map((m) => (
        m.hostname === hostname ? { ...m, ...saved } : m
      )))
      notify(`Informations de ${hostname} enregistrées.`, 'success')
    } catch (err) {
      notify(err.message || 'Erreur lors de la sauvegarde des informations.', 'danger')
      throw err
    }
  }

  const handleWakeMachine = async (machine) => {
    try {
      await api.wakeMachine(machine.hostname, machine.mac)
      notify(`Paquet Wake-on-LAN envoyé à ${machine.hostname}.`, 'success')
    } catch (err) {
      notify(err.message || 'Erreur lors du réveil du poste.', 'danger')
    }
  }

  const handleWakeRoom = async () => {
    try {
      await Promise.all(roomMachines.map((m) => api.wakeMachine(m.hostname, m.mac)))
      notify(`Paquets Wake-on-LAN envoyés aux ${roomMachines.length} postes de ${room.id}.`, 'success')
    } catch (err) {
      notify(err.message || 'Erreur lors du réveil de la salle.', 'danger')
    }
  }

  const handleLockRoom = async () => {
    try {
      await api.lockRoom(room.id, 'lock', 'Attention au professeur')
      notify(`Salle ${room.id} verrouillée (Veyon).`, 'info')
    } catch (err) {
      notify(err.message || 'Erreur lors du verrouillage.', 'danger')
    }
  }

  const openSshPopup = (hostname = '') => {
    setSshTargetHost(hostname)
    setSshModalOpen(true)
  }

  if (!building) {
    return (
      <Card title="Bâtiment introuvable">
        <p>Ce bâtiment n’existe pas dans le parc.</p>
        <Button variant="primary" icon="arrowLeft" onClick={() => navigate('fleet')}>Retour au parc</Button>
      </Card>
    )
  }

  if (!room) {
    return (
      <Card title="Salle introuvable">
        <p>Cette salle n’existe pas dans ce bâtiment.</p>
        <Button variant="primary" icon="arrowLeft" onClick={() => navigateBuilding(building)}>
          Retour à {building.name}
        </Button>
      </Card>
    )
  }

  const canSsh = permissions['parc.ssh_exec'] !== false
  const selectedMachine = roomMachines.find((m) => m.hostname === selectedHost) || roomMachines[0] || null
  const onlineCount = roomMachines.filter((m) => m.status === 'online').length
  const offlineCount = roomMachines.length - onlineCount

  return (
    <>
      <div className="fleet-split">
        <Card
          title={`Salle ${room.name}`}
          subtitle={editMode ? 'Glissez les postes sur la grille pour organiser la salle' : `${roomMachines.length} poste(s) · ${building.name}`}
          actions={
            <div className="fleet-header-actions">
              <Button size="sm" icon="arrowLeft" onClick={() => navigateBuilding(building)}>Bâtiment</Button>
              {!editMode && canSsh && (
                <Button size="sm" icon="server" onClick={() => openSshPopup('')}>SSH salle</Button>
              )}
              {!editMode && (
                <>
                  <Button size="sm" icon="lock" onClick={handleLockRoom}>Verrouiller</Button>
                  <Button size="sm" icon="zap" onClick={handleWakeRoom}>Réveiller</Button>
                </>
              )}
              {editMode ? (
                <>
                  <Button size="sm" onClick={handleCancelEdit}>Annuler</Button>
                  <Button size="sm" variant="primary" icon="save" onClick={handleSaveLayout}>Enregistrer le plan</Button>
                </>
              ) : (
                <Button size="sm" variant="primary" icon="pencil" onClick={() => setEditMode(true)}>Éditer le plan</Button>
              )}
            </div>
          }
        >
          <div className="fleet-canvas-scroll" ref={scrollRef}>
            {roomMachines.length === 0 ? (
              <EmptyState
                icon="monitor"
                title="Aucun poste"
                description="Aucun poste n'est rattaché à cette salle."
                compact
              />
            ) : (
              <div
                className={`fleet-canvas ${editMode ? 'is-editing' : ''}`}
                style={{
                  width: cols * CELL,
                  height: rows * CELL,
                  backgroundSize: `${CELL}px ${CELL}px`,
                }}
              >
                {roomMachines.map((m, idx) => {
                  const pos = getPos(m.hostname, idx)
                  const online = m.status === 'online'
                  const isSel = selectedMachine?.hostname === m.hostname
                  const accent = m.updates > 0 ? '#d97706' : (online ? '#16a34a' : '#94a3b8')
                  return (
                    <div
                      key={m.hostname}
                      role="button"
                      tabIndex={0}
                      className={`room-pc-node ${isSel ? 'selected' : ''} ${editMode ? 'editable' : ''}`}
                      style={{
                        left: pos.x * CELL,
                        top: pos.y * CELL,
                        '--pc-accent': accent,
                      }}
                      onPointerDown={(e) => startDrag(e, m.hostname, idx)}
                      onClick={(e) => {
                        e.stopPropagation()
                        setSelectedHost(m.hostname)
                      }}
                      onDoubleClick={() => {
                        if (!editMode && canSsh) openSshPopup(m.hostname)
                      }}
                    >
                      <div className="room-pc-head">
                        <Icon name="monitor" size={13} />
                        <span className={`fleet-dot ${m.updates > 0 ? 'warn' : (online ? 'ok' : 'idle')}`} />
                      </div>
                      <div className="room-pc-name" title={m.hostname}>{m.hostname}</div>
                      <div className="room-pc-sub">
                        {m.screen_number ? `Écr. ${m.screen_number}` : (m.ip || '—')}
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </Card>

        <Card
          title={selectedMachine ? selectedMachine.hostname : `Salle ${room.name}`}
          subtitle={selectedMachine ? `${room.name} · ${building.name}` : 'Détails de la salle'}
        >
          <div className="room-detail-scroll">
            <div className="room-summary-strip">
              <div className="room-summary-pill">
                <small>Allumés</small>
                <strong>{onlineCount} / {roomMachines.length}</strong>
              </div>
              <div className="room-summary-pill">
                <small>Hors ligne</small>
                <strong>{offlineCount}</strong>
              </div>
              <div className="room-summary-pill">
                <small>Capacité</small>
                <strong>{room.capacity || 24}</strong>
              </div>
            </div>

            <MachineInfo
              machine={selectedMachine}
              building={building}
              canSsh={canSsh}
              onSaveMeta={handleSaveMeta}
              onOpenSsh={openSshPopup}
              onWakeMachine={handleWakeMachine}
            />
          </div>
        </Card>
      </div>

      <SshExecModal
        open={sshModalOpen}
        onClose={() => setSshModalOpen(false)}
        room={room}
        machines={roomMachines}
        initialHost={sshTargetHost}
        currentUser={currentUser}
        notify={notify}
      />
    </>
  )
}
