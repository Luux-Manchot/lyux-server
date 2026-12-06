import React, { useEffect, useMemo, useRef, useState } from 'react'
import { Badge, Button, Card, EmptyState, IconButton, Toggle } from '../../components.jsx'
import { Icon } from '../../icons.jsx'
import { api } from '../../api/client.js'
import RoomModal from './components/RoomModal.jsx'
import './Parc.css'

const CELL = 28
const GRID_COLS = 28
const GRID_ROWS = 16

const PRESET_COLORS = [
  { id: 'brand', hex: '#2563eb', label: 'Bleu' },
  { id: 'success', hex: '#16a34a', label: 'Vert' },
  { id: 'violet', hex: '#7c3aed', label: 'Violet' },
  { id: 'warning', hex: '#d97706', label: 'Ambre' },
  { id: 'teal', hex: '#0d9488', label: 'Turquoise' },
  { id: 'slate', hex: '#475569', label: 'Ardoise' },
]

function defaultBoxForIndex(idx) {
  const col = idx % 3
  const row = Math.floor(idx / 3)
  return {
    x: 1 + col * 8,
    y: 1 + row * 5,
    w: 7,
    h: 4,
    color: PRESET_COLORS[idx % PRESET_COLORS.length].hex,
  }
}

export default function Parc({ notify, buildings, onCreateBuilding, navigateBuilding }) {
  const [rooms, setRooms] = useState([])
  const [machines, setMachines] = useState([])
  const [layout, setLayout] = useState({})
  const [savedLayout, setSavedLayout] = useState({})
  const [editMode, setEditMode] = useState(false)
  const [selectedId, setSelectedId] = useState(null)
  const [enrollment, setEnrollment] = useState(true)
  const [showRoomModal, setShowRoomModal] = useState(false)
  const [newRoomName, setNewRoomName] = useState('')
  const [roomBuildingId, setRoomBuildingId] = useState('')
  const dragRef = useRef(null)

  useEffect(() => {
    api.getRooms()
      .then((list) => {
        if (Array.isArray(list)) {
          setRooms(list.map((r) => ({ ...r, buildingId: r.building_id || r.buildingId })))
        }
      })
      .catch(() => {})
    api.getMachines()
      .then((list) => {
        if (Array.isArray(list)) setMachines(list)
      })
      .catch(() => {})
    api.getSettings()
      .then((res) => {
        if (typeof res?.enrollment_enabled === 'boolean') setEnrollment(res.enrollment_enabled)
      })
      .catch(() => {})
    api.getBuildingsLayout()
      .then((res) => {
        if (res?.layout && typeof res.layout === 'object') {
          setLayout(res.layout)
          setSavedLayout(res.layout)
        }
      })
      .catch(() => {})
  }, [])

  useEffect(() => {
    if (buildings.length > 0 && !buildings.some((b) => b.id === selectedId)) {
      setSelectedId(buildings[0].id)
    }
    if (buildings.length > 0 && !buildings.some((b) => b.id === roomBuildingId)) {
      setRoomBuildingId(buildings[0].id)
    }
  }, [buildings, selectedId, roomBuildingId])

  const getBox = (buildingId, idx) => {
    const entry = layout[buildingId]
    if (entry && typeof entry.x === 'number' && typeof entry.y === 'number') {
      return {
        x: Math.max(0, Math.min(GRID_COLS - 3, entry.x)),
        y: Math.max(0, Math.min(GRID_ROWS - 2, entry.y)),
        w: Math.max(3, Math.min(GRID_COLS, entry.w || 7)),
        h: Math.max(2, Math.min(GRID_ROWS, entry.h || 4)),
        color: entry.color || PRESET_COLORS[idx % PRESET_COLORS.length].hex,
      }
    }
    return defaultBoxForIndex(idx)
  }

  useEffect(() => {
    const onPointerMove = (e) => {
      const d = dragRef.current
      if (!d) return
      const dx = Math.round((e.clientX - d.startX) / CELL)
      const dy = Math.round((e.clientY - d.startY) / CELL)
      setLayout((prev) => {
        const cur = prev[d.id] || d.origin
        if (d.mode === 'move') {
          const nx = Math.max(0, Math.min(GRID_COLS - d.origin.w, d.origin.x + dx))
          const ny = Math.max(0, Math.min(GRID_ROWS - d.origin.h, d.origin.y + dy))
          return { ...prev, [d.id]: { ...cur, x: nx, y: ny, w: d.origin.w, h: d.origin.h, color: d.origin.color } }
        }
        const nw = Math.max(3, Math.min(GRID_COLS - d.origin.x, d.origin.w + (d.axis !== 'y' ? dx : 0)))
        const nh = Math.max(2, Math.min(GRID_ROWS - d.origin.y, d.origin.h + (d.axis !== 'x' ? dy : 0)))
        return { ...prev, [d.id]: { ...cur, x: d.origin.x, y: d.origin.y, w: nw, h: nh, color: d.origin.color } }
      })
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
  }, [])

  const startDrag = (e, buildingId, idx, mode, axis = 'both') => {
    if (!editMode) return
    e.stopPropagation()
    e.preventDefault()
    setSelectedId(buildingId)
    dragRef.current = {
      id: buildingId,
      mode,
      axis,
      startX: e.clientX,
      startY: e.clientY,
      origin: getBox(buildingId, idx),
    }
  }

  const handleSaveLayout = async () => {
    const full = {}
    buildings.forEach((b, idx) => {
      full[b.id] = getBox(b.id, idx)
    })
    try {
      await api.saveBuildingsLayout(full)
      setLayout(full)
      setSavedLayout(full)
      setEditMode(false)
      notify('Plan des bâtiments enregistré.', 'success')
    } catch (err) {
      notify(err.message || 'Impossible de sauvegarder le plan.', 'danger')
    }
  }

  const handleCancelEdit = () => {
    setLayout(savedLayout)
    setEditMode(false)
  }

  const handleToggleEnrollment = async (nextValue) => {
    const prev = enrollment
    setEnrollment(nextValue)
    try {
      await api.saveSettings({ enrollment_enabled: nextValue })
      notify(nextValue ? 'Enrôlement des postes activé.' : 'Enrôlement des postes désactivé.', nextValue ? 'success' : 'warning')
    } catch (err) {
      setEnrollment(prev)
      notify(err.message || 'Impossible de modifier l’état de l’enrôlement.', 'danger')
    }
  }

  const createRoom = async () => {
    const id = newRoomName.trim().toUpperCase()
    if (!id) {
      notify('Saisissez un nom de salle.', 'warning')
      return
    }
    try {
      const res = await api.createRoom({
        id,
        name: id,
        building_id: roomBuildingId,
        profile: 'standard',
        capacity: 24,
        teacher: '',
      })
      const created = res?.room || { id, buildingId: roomBuildingId, profile: 'standard', capacity: 24, teacher: '' }
      setRooms((prev) => [...prev, { ...created, buildingId: created.building_id || roomBuildingId }])
      setShowRoomModal(false)
      setNewRoomName('')
      notify(`Salle ${id} créée.`, 'success')
    } catch (err) {
      notify(err.message || 'Erreur lors de la création de la salle.', 'danger')
    }
  }

  const buildingStats = (buildingId) => {
    const bRooms = rooms.filter((r) => r.buildingId === buildingId)
    const roomIds = new Set(bRooms.map((r) => r.id))
    const bMachines = machines.filter((m) => roomIds.has(m.room))
    const offline = bMachines.filter((m) => m.status !== 'online').length
    const pendingUpdates = bMachines.filter((m) => (m.updates || 0) > 0).length
    return {
      rooms: bRooms,
      roomsCount: bRooms.length,
      machinesCount: bMachines.length,
      onlineCount: bMachines.length - offline,
      offlineCount: offline,
      pendingUpdates,
      issues: offline + pendingUpdates,
    }
  }

  const selectedIndex = buildings.findIndex((b) => b.id === selectedId)
  const selectedBuilding = selectedIndex >= 0 ? buildings[selectedIndex] : buildings[0] || null
  const selectedStats = useMemo(
    () => (selectedBuilding ? buildingStats(selectedBuilding.id) : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [selectedBuilding, rooms, machines]
  )
  const selectedBox = selectedBuilding ? getBox(selectedBuilding.id, Math.max(0, selectedIndex)) : null

  return (
    <>
      <div className="fleet-split">
        <Card
          title="Plan de l'établissement"
          subtitle={editMode ? 'Déplacez et redimensionnez les bâtiments sur la grille' : `${buildings.length} bâtiment(s)`}
          actions={
            <div className="fleet-header-actions">
              <div className="inline-toggle">
                <span>Enrôlement</span>
                <Toggle checked={enrollment} onChange={handleToggleEnrollment} label="Enrôlement des postes" />
              </div>
              {editMode ? (
                <>
                  <Button size="sm" onClick={handleCancelEdit}>Annuler</Button>
                  <Button size="sm" variant="primary" icon="save" onClick={handleSaveLayout}>Enregistrer le plan</Button>
                </>
              ) : (
                <>
                  <Button size="sm" icon="plus" onClick={onCreateBuilding}>Bâtiment</Button>
                  <Button size="sm" icon="plus" onClick={() => setShowRoomModal(true)}>Salle</Button>
                  <Button size="sm" variant="primary" icon="pencil" onClick={() => setEditMode(true)}>Éditer le plan</Button>
                </>
              )}
            </div>
          }
        >
          <div className="fleet-canvas-scroll">
            {buildings.length === 0 ? (
              <EmptyState icon="building" title="Aucun bâtiment" description="Ajoutez un bâtiment pour commencer votre plan." compact />
            ) : (
              <div
                className={`fleet-canvas ${editMode ? 'is-editing' : ''}`}
                style={{
                  width: GRID_COLS * CELL,
                  height: GRID_ROWS * CELL,
                  backgroundSize: `${CELL}px ${CELL}px`,
                }}
                onClick={() => !editMode && setSelectedId(null)}
              >
                {buildings.map((b, idx) => {
                  const box = getBox(b.id, idx)
                  const stats = buildingStats(b.id)
                  const isSel = selectedBuilding?.id === b.id
                  return (
                    <div
                      key={b.id}
                      role="button"
                      tabIndex={0}
                      className={`fleet-block ${isSel ? 'selected' : ''} ${editMode ? 'editable' : ''}`}
                      style={{
                        left: box.x * CELL,
                        top: box.y * CELL,
                        width: box.w * CELL,
                        height: box.h * CELL,
                        '--block-color': box.color,
                      }}
                      onPointerDown={(e) => startDrag(e, b.id, idx, 'move')}
                      onClick={(e) => {
                        e.stopPropagation()
                        setSelectedId(b.id)
                      }}
                      onDoubleClick={() => !editMode && navigateBuilding(b)}
                    >
                      <div className="fleet-block-bar" />
                      <div className="fleet-block-inner">
                        <div className="fleet-block-head">
                          <strong>{b.name}</strong>
                          <span className={`fleet-dot ${stats.issues > 0 ? 'warn' : (stats.machinesCount > 0 ? 'ok' : 'idle')}`} />
                        </div>
                        <div className="fleet-block-meta">
                          <span>{stats.roomsCount} salle{stats.roomsCount > 1 ? 's' : ''}</span>
                          <span>·</span>
                          <span>{stats.onlineCount}/{stats.machinesCount} PC</span>
                        </div>
                      </div>

                      {editMode && (
                        <>
                          <div className="fleet-handle handle-e" onPointerDown={(e) => startDrag(e, b.id, idx, 'resize', 'x')} />
                          <div className="fleet-handle handle-s" onPointerDown={(e) => startDrag(e, b.id, idx, 'resize', 'y')} />
                          <div className="fleet-handle handle-se" onPointerDown={(e) => startDrag(e, b.id, idx, 'resize', 'both')} />
                        </>
                      )}
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </Card>

        <Card
          title={selectedBuilding ? selectedBuilding.name : 'Détails du bâtiment'}
          subtitle={selectedBuilding ? (selectedBuilding.description || selectedBuilding.id) : 'Sélectionnez un bâtiment'}
        >
          {!selectedBuilding || !selectedStats ? (
            <EmptyState icon="building" title="Aucun bâtiment sélectionné" description="Cliquez sur une zone du plan pour voir ses informations." compact />
          ) : (
            <div className="fleet-detail">
              <div className="fleet-detail-status">
                {selectedStats.issues > 0 ? (
                  <Badge tone="warning" dot>{selectedStats.issues} alerte{selectedStats.issues > 1 ? 's' : ''}</Badge>
                ) : (
                  <Badge tone={selectedStats.machinesCount > 0 ? 'success' : 'neutral'} dot>
                    {selectedStats.machinesCount > 0 ? 'Opérationnel' : 'Aucun poste'}
                  </Badge>
                )}
              </div>

              <div className="fleet-detail-rows">
                <div className="info-row">
                  <span className="info-label">Salles</span>
                  <span className="info-value">{selectedStats.roomsCount}</span>
                </div>
                <div className="info-row">
                  <span className="info-label">PC allumés</span>
                  <span className="info-value">{selectedStats.onlineCount} / {selectedStats.machinesCount}</span>
                </div>
                <div className="info-row">
                  <span className="info-label">Hors ligne</span>
                  <span className="info-value">{selectedStats.offlineCount}</span>
                </div>
                <div className="info-row">
                  <span className="info-label">Mises à jour</span>
                  <span className="info-value">{selectedStats.pendingUpdates}</span>
                </div>
              </div>

              {editMode && selectedBox && (
                <div className="fleet-color-section">
                  <span className="info-label">Couleur & taille ({selectedBox.w} × {selectedBox.h} cases)</span>
                  <div className="fleet-color-swatches">
                    {PRESET_COLORS.map((c) => (
                      <button
                        key={c.id}
                        type="button"
                        className={`fleet-swatch ${selectedBox.color === c.hex ? 'active' : ''}`}
                        style={{ background: c.hex }}
                        title={c.label}
                        onClick={() => setLayout((prev) => ({
                          ...prev,
                          [selectedBuilding.id]: { ...selectedBox, color: c.hex },
                        }))}
                      />
                    ))}
                  </div>
                </div>
              )}

              <div className="fleet-rooms-preview">
                <span className="info-label">Salles du bâtiment</span>
                <div className="group-chips" style={{ marginTop: 6 }}>
                  {selectedStats.rooms.length === 0 ? (
                    <span className="muted" style={{ fontSize: 11.5 }}>Aucune salle</span>
                  ) : (
                    selectedStats.rooms.map((r) => (
                      <span className="group-chip" key={r.id}>{r.id}</span>
                    ))
                  )}
                </div>
              </div>

              <div className="fleet-detail-actions">
                <Button variant="primary" icon="chevronRight" onClick={() => navigateBuilding(selectedBuilding)}>
                  Accéder au bâtiment
                </Button>
                <IconButton
                  icon="trash"
                  tone="danger"
                  label={`Supprimer ${selectedBuilding.name}`}
                  onClick={async () => {
                    try {
                      await api.deleteBuilding(selectedBuilding.id)
                      notify(`Bâtiment ${selectedBuilding.name} supprimé.`, 'info')
                    } catch (err) {
                      notify(err.message || 'Impossible de supprimer ce bâtiment.', 'danger')
                    }
                  }}
                />
              </div>
            </div>
          )}
        </Card>
      </div>

      <RoomModal
        open={showRoomModal}
        name={newRoomName}
        onNameChange={setNewRoomName}
        buildingId={roomBuildingId}
        onBuildingChange={setRoomBuildingId}
        buildings={buildings}
        onClose={() => setShowRoomModal(false)}
        onCreate={createRoom}
      />
    </>
  )
}
