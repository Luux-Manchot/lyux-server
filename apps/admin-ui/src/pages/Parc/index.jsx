import React, { useEffect, useMemo, useRef, useState } from 'react'
import { Badge, Button, Card, EmptyState, IconButton, Toggle } from '../../components.jsx'
import { Icon } from '../../icons.jsx'
import { api } from '../../api/client.js'
import RoomModal from './components/RoomModal.jsx'
import './Parc.css'

const CELL = 16

const PRESET_COLORS = [
  '#2563eb', // Bleu
  '#4f46e5', // Indigo
  '#7c3aed', // Violet
  '#db2777', // Rose
  '#dc2626', // Rouge
  '#ea580c', // Orange
  '#d97706', // Ambre
  '#16a34a', // Vert
  '#059669', // Émeraude
  '#0d9488', // Turquoise
  '#0284c7', // Cyan
  '#475569', // Ardoise
]

function rectToPoints(x, y, w, h) {
  return [
    { x, y },
    { x: x + w, y },
    { x: x + w, y: y + h },
    { x, y: y + h },
  ]
}

function lShapePoints(x, y, w, h) {
  const hw = Math.max(3, Math.round(w / 2))
  const hh = Math.max(3, Math.round(h / 2))
  return [
    { x, y },
    { x: x + w, y },
    { x: x + w, y: y + hh },
    { x: x + hw, y: y + hh },
    { x: x + hw, y: y + h },
    { x, y: y + h },
  ]
}

function diagonalPoints(x, y, w, h) {
  const cut = Math.max(2, Math.round(w * 0.3))
  return [
    { x, y },
    { x: x + w - cut, y },
    { x: x + w, y: y + h },
    { x, y: y + h },
  ]
}

function defaultBoxForIndex(idx) {
  const col = idx % 4
  const row = Math.floor(idx / 4)
  const x = 2 + col * 12
  const y = 2 + row * 9
  const w = 10
  const h = 7
  return {
    points: rectToPoints(x, y, w, h),
    color: PRESET_COLORS[idx % PRESET_COLORS.length],
  }
}

function normalizeBuildingShape(entry, idx) {
  if (entry && Array.isArray(entry.points) && entry.points.length >= 3) {
    return {
      points: entry.points.map((p) => ({ x: Math.round(p.x), y: Math.round(p.y) })),
      color: entry.color || PRESET_COLORS[idx % PRESET_COLORS.length],
    }
  }
  if (entry && typeof entry.x === 'number' && typeof entry.y === 'number') {
    const x = Math.round(entry.x * 1.5)
    const y = Math.round(entry.y * 1.5)
    const w = Math.max(6, Math.round((entry.w || 6) * 1.5))
    const h = Math.max(4, Math.round((entry.h || 4) * 1.5))
    return {
      points: rectToPoints(x, y, w, h),
      color: entry.color || PRESET_COLORS[idx % PRESET_COLORS.length],
    }
  }
  return defaultBoxForIndex(idx)
}

function polygonBounds(points) {
  let minX = Infinity
  let minY = Infinity
  let maxX = -Infinity
  let maxY = -Infinity
  for (const p of points) {
    if (p.x < minX) minX = p.x
    if (p.y < minY) minY = p.y
    if (p.x > maxX) maxX = p.x
    if (p.y > maxY) maxY = p.y
  }
  return { minX, minY, maxX, maxY, w: maxX - minX, h: maxY - minY }
}

function polygonCenter(points) {
  const sum = points.reduce((acc, p) => ({ x: acc.x + p.x, y: acc.y + p.y }), { x: 0, y: 0 })
  return { x: sum.x / points.length, y: sum.y / points.length }
}

function roundedPolygonPath(pointsPx, radius = 9) {
  const n = pointsPx.length
  if (n < 3) return ''
  const parts = []
  for (let i = 0; i < n; i += 1) {
    const prev = pointsPx[(i - 1 + n) % n]
    const curr = pointsPx[i]
    const next = pointsPx[(i + 1) % n]
    const v1x = prev.x - curr.x
    const v1y = prev.y - curr.y
    const v2x = next.x - curr.x
    const v2y = next.y - curr.y
    const len1 = Math.hypot(v1x, v1y) || 1
    const len2 = Math.hypot(v2x, v2y) || 1
    const r = Math.min(radius, len1 / 2.2, len2 / 2.2)
    const p1x = curr.x + (v1x / len1) * r
    const p1y = curr.y + (v1y / len1) * r
    const p2x = curr.x + (v2x / len2) * r
    const p2y = curr.y + (v2y / len2) * r
    parts.push(i === 0 ? `M ${p1x.toFixed(1)} ${p1y.toFixed(1)}` : `L ${p1x.toFixed(1)} ${p1y.toFixed(1)}`)
    parts.push(`Q ${curr.x.toFixed(1)} ${curr.y.toFixed(1)} ${p2x.toFixed(1)} ${p2y.toFixed(1)}`)
  }
  parts.push('Z')
  return parts.join(' ')
}

export default function Parc({ notify, buildings, onCreateBuilding, onBuildingsChanged, navigateBuilding }) {
  const [rooms, setRooms] = useState([])
  const [machines, setMachines] = useState([])
  const [layout, setLayout] = useState({})
  const [savedLayout, setSavedLayout] = useState({})
  const [editMode, setEditMode] = useState(false)
  const [selectedId, setSelectedId] = useState(null)
  const [buildingDrafts, setBuildingDrafts] = useState({})
  const [enrollment, setEnrollment] = useState(true)
  const [showRoomModal, setShowRoomModal] = useState(false)
  const [newRoomName, setNewRoomName] = useState('')
  const [roomBuildingId, setRoomBuildingId] = useState('')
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

  const cols = Math.max(24, Math.floor(canvasSize.width / CELL))
  const rows = Math.max(16, Math.floor(canvasSize.height / CELL))

  const getShape = (buildingId, idx) => normalizeBuildingShape(layout[buildingId], idx)

  useEffect(() => {
    const onPointerMove = (e) => {
      const d = dragRef.current
      if (!d) return
      const dx = Math.round((e.clientX - d.startX) / CELL)
      const dy = Math.round((e.clientY - d.startY) / CELL)

      setLayout((prev) => {
        const origin = d.origin
        if (d.mode === 'move') {
          const bounds = polygonBounds(origin.points)
          const clampedDx = Math.max(-bounds.minX, Math.min(cols - bounds.maxX, dx))
          const clampedDy = Math.max(-bounds.minY, Math.min(rows - bounds.maxY, dy))
          return {
            ...prev,
            [d.id]: {
              ...origin,
              points: origin.points.map((p) => ({ x: p.x + clampedDx, y: p.y + clampedDy })),
            },
          }
        }
        if (d.mode === 'vertex') {
          const pt = origin.points[d.vertexIndex]
          const nx = Math.max(0, Math.min(cols, pt.x + dx))
          const ny = Math.max(0, Math.min(rows, pt.y + dy))
          const nextPts = origin.points.map((p, i) => (i === d.vertexIndex ? { x: nx, y: ny } : p))
          return {
            ...prev,
            [d.id]: { ...origin, points: nextPts },
          }
        }
        return prev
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
  }, [cols, rows])

  const startDrag = (e, buildingId, idx, mode, vertexIndex = null) => {
    if (!editMode) return
    e.stopPropagation()
    e.preventDefault()
    setSelectedId(buildingId)
    dragRef.current = {
      id: buildingId,
      mode,
      vertexIndex,
      startX: e.clientX,
      startY: e.clientY,
      origin: getShape(buildingId, idx),
    }
  }

  const insertEdgePoint = (buildingId, idx, edgeIndex) => {
    const shape = getShape(buildingId, idx)
    const p1 = shape.points[edgeIndex]
    const p2 = shape.points[(edgeIndex + 1) % shape.points.length]
    const mid = { x: Math.round((p1.x + p2.x) / 2), y: Math.round((p1.y + p2.y) / 2) }
    const nextPts = [...shape.points]
    nextPts.splice(edgeIndex + 1, 0, mid)
    setLayout((prev) => ({ ...prev, [buildingId]: { ...shape, points: nextPts } }))
  }

  const removeVertex = (buildingId, idx, vertexIndex) => {
    const shape = getShape(buildingId, idx)
    if (shape.points.length <= 3) {
      notify('Un bâtiment doit conserver au moins 3 points.', 'warning')
      return
    }
    const nextPts = shape.points.filter((_, i) => i !== vertexIndex)
    setLayout((prev) => ({ ...prev, [buildingId]: { ...shape, points: nextPts } }))
  }

  const applyPresetShape = (buildingId, idx, preset) => {
    const shape = getShape(buildingId, idx)
    const b = polygonBounds(shape.points)
    const w = Math.max(6, b.w)
    const h = Math.max(4, b.h)
    const x = Math.min(cols - w, Math.max(0, b.minX))
    const y = Math.min(rows - h, Math.max(0, b.minY))
    const nextPts = preset === 'l'
      ? lShapePoints(x, y, w, h)
      : (preset === 'diag' ? diagonalPoints(x, y, w, h) : rectToPoints(x, y, w, h))
    setLayout((prev) => ({ ...prev, [buildingId]: { ...shape, points: nextPts } }))
  }

  const handleSaveLayout = async () => {
    const full = {}
    buildings.forEach((b, idx) => {
      full[b.id] = getShape(b.id, idx)
    })
    try {
      await api.saveBuildingsLayout(full)
      const metaUpdates = Object.entries(buildingDrafts).filter(([id, draft]) => {
        const orig = buildings.find((b) => b.id === id)
        if (!orig) return false
        const nextName = draft.name.trim() || orig.name
        const nextDesc = draft.description.trim()
        return nextName !== orig.name || nextDesc !== (orig.description || '')
      })
      for (const [id, draft] of metaUpdates) {
        const orig = buildings.find((b) => b.id === id)
        await api.createBuilding({
          id,
          name: draft.name.trim() || orig.name,
          description: draft.description.trim(),
        })
      }
      if (metaUpdates.length > 0) {
        await onBuildingsChanged?.()
      }
      setLayout(full)
      setSavedLayout(full)
      setBuildingDrafts({})
      setEditMode(false)
      notify('Plan des bâtiments enregistré.', 'success')
    } catch (err) {
      notify(err.message || 'Impossible de sauvegarder le plan.', 'danger')
    }
  }

  const handleCancelEdit = () => {
    setLayout(savedLayout)
    setBuildingDrafts({})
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
  const selectedShape = selectedBuilding ? getShape(selectedBuilding.id, Math.max(0, selectedIndex)) : null

  return (
    <>
      <div className="fleet-split">
        <Card
          title="Plan de l'établissement"
          subtitle={editMode ? 'Glissez les bâtiments ou déplacez les points pour créer des angles et diagonales' : `${buildings.length} bâtiment(s)`}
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
          <div className="fleet-canvas-scroll" ref={scrollRef}>
            {buildings.length === 0 ? (
              <EmptyState icon="building" title="Aucun bâtiment" description="Ajoutez un bâtiment pour commencer votre plan." compact />
            ) : (
              <div
                className={`fleet-canvas ${editMode ? 'is-editing' : ''}`}
                style={{
                  width: cols * CELL,
                  height: rows * CELL,
                  backgroundSize: `${CELL}px ${CELL}px`,
                }}
              >
                <svg
                  className="fleet-svg-layer"
                  width={cols * CELL}
                  height={rows * CELL}
                  viewBox={`0 0 ${cols * CELL} ${rows * CELL}`}
                >
                  <defs>
                    {buildings.map((b, idx) => {
                      const shape = getShape(b.id, idx)
                      const pxPts = shape.points.map((p) => ({ x: p.x * CELL, y: p.y * CELL }))
                      const d = roundedPolygonPath(pxPts, 9)
                      return (
                        <clipPath id={`fleet-clip-${b.id}`} key={`clip-${b.id}`}>
                          <path d={d} />
                        </clipPath>
                      )
                    })}
                  </defs>
                  {buildings.map((b, idx) => {
                    const shape = getShape(b.id, idx)
                    const isSel = selectedBuilding?.id === b.id
                    const pxPts = shape.points.map((p) => ({ x: p.x * CELL, y: p.y * CELL }))
                    const d = roundedPolygonPath(pxPts, 9)
                    const bounds = polygonBounds(shape.points)
                    return (
                      <g key={b.id}>
                        <path
                          d={d}
                          className={`fleet-polygon ${isSel ? 'selected' : ''} ${editMode ? 'editable' : ''}`}
                          style={{
                            '--block-color': shape.color,
                            stroke: isSel ? shape.color : 'var(--border-strong)',
                            strokeWidth: isSel ? 2 : 1,
                          }}
                          onPointerDown={(e) => startDrag(e, b.id, idx, 'move')}
                          onClick={(e) => {
                            e.stopPropagation()
                            setSelectedId(b.id)
                          }}
                          onDoubleClick={() => !editMode && navigateBuilding(b)}
                        />
                        <rect
                          x={bounds.minX * CELL}
                          y={bounds.minY * CELL}
                          width={bounds.w * CELL}
                          height={5}
                          fill={shape.color}
                          clipPath={`url(#fleet-clip-${b.id})`}
                          style={{ pointerEvents: 'none' }}
                        />

                        {editMode && isSel && shape.points.map((pt, eIdx) => {
                          const nextPt = shape.points[(eIdx + 1) % shape.points.length]
                          const mx = ((pt.x + nextPt.x) / 2) * CELL
                          const my = ((pt.y + nextPt.y) / 2) * CELL
                          return (
                            <g
                              key={`mid-${eIdx}`}
                              className="fleet-mid-handle"
                              onClick={(e) => {
                                e.stopPropagation()
                                insertEdgePoint(b.id, idx, eIdx)
                              }}
                            >
                              <circle cx={mx} cy={my} r={6} />
                              <text x={mx} y={my + 3.5} textAnchor="middle">+</text>
                            </g>
                          )
                        })}

                        {editMode && isSel && shape.points.map((pt, vIdx) => (
                          <circle
                            key={`v-${vIdx}`}
                            cx={pt.x * CELL}
                            cy={pt.y * CELL}
                            r={6.5}
                            className="fleet-vertex-handle"
                            style={{ stroke: shape.color }}
                            onPointerDown={(e) => startDrag(e, b.id, idx, 'vertex', vIdx)}
                            onContextMenu={(e) => {
                              e.preventDefault()
                              e.stopPropagation()
                              removeVertex(b.id, idx, vIdx)
                            }}
                          >
                            <title>Glisser pour déplacer · Clic droit pour supprimer</title>
                          </circle>
                        ))}
                      </g>
                    )
                  })}
                </svg>

                {buildings.map((b, idx) => {
                  const shape = getShape(b.id, idx)
                  const stats = buildingStats(b.id)
                  const center = polygonCenter(shape.points)
                  const isSel = selectedBuilding?.id === b.id
                  return (
                    <div
                      key={`lbl-${b.id}`}
                      className={`fleet-label-card ${isSel ? 'selected' : ''}`}
                      style={{
                        left: center.x * CELL,
                        top: center.y * CELL,
                      }}
                    >
                      <div className="fleet-label-head">
                        <span className={`fleet-dot ${stats.issues > 0 ? 'warn' : (stats.machinesCount > 0 ? 'ok' : 'idle')}`} />
                        <strong>{b.name}</strong>
                      </div>
                      <small>{stats.roomsCount} s. · {stats.onlineCount}/{stats.machinesCount} PC</small>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </Card>

        <Card
          title={selectedBuilding ? (editMode ? (buildingDrafts[selectedBuilding.id]?.name ?? selectedBuilding.name) : selectedBuilding.name) : 'Détails du bâtiment'}
          subtitle={selectedBuilding ? ((editMode ? (buildingDrafts[selectedBuilding.id]?.description ?? selectedBuilding.description) : selectedBuilding.description) || selectedBuilding.id) : 'Sélectionnez un bâtiment'}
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

              {editMode && selectedShape && (
                <div className="fleet-color-section">
                  <div className="fleet-edit-fields">
                    <label className="fleet-edit-field">
                      <span className="info-label">Nom du bâtiment</span>
                      <input
                        type="text"
                        className="fleet-edit-input"
                        value={buildingDrafts[selectedBuilding.id]?.name ?? selectedBuilding.name ?? ''}
                        placeholder="Ex. Bâtiment A"
                        onChange={(e) => {
                          const value = e.target.value
                          setBuildingDrafts((prev) => ({
                            ...prev,
                            [selectedBuilding.id]: {
                              name: value,
                              description: prev[selectedBuilding.id]?.description ?? selectedBuilding.description ?? '',
                            },
                          }))
                        }}
                      />
                    </label>
                    <label className="fleet-edit-field">
                      <span className="info-label">Description</span>
                      <textarea
                        className="fleet-edit-textarea"
                        rows={2}
                        value={buildingDrafts[selectedBuilding.id]?.description ?? selectedBuilding.description ?? ''}
                        placeholder="Description du bâtiment (optionnel)..."
                        onChange={(e) => {
                          const value = e.target.value
                          setBuildingDrafts((prev) => ({
                            ...prev,
                            [selectedBuilding.id]: {
                              name: prev[selectedBuilding.id]?.name ?? selectedBuilding.name ?? '',
                              description: value,
                            },
                          }))
                        }}
                      />
                    </label>
                  </div>
                  <div className="fleet-color-head">
                    <span className="info-label">Couleur & Forme ({selectedShape.points.length} pts)</span>
                    <input
                      type="color"
                      className="fleet-color-picker"
                      value={selectedShape.color}
                      title="Couleur personnalisée"
                      onChange={(e) => setLayout((prev) => ({
                        ...prev,
                        [selectedBuilding.id]: { ...selectedShape, color: e.target.value },
                      }))}
                    />
                  </div>
                  <div className="fleet-color-swatches">
                    {PRESET_COLORS.map((hex) => (
                      <button
                        key={hex}
                        type="button"
                        className={`fleet-swatch ${selectedShape.color === hex ? 'active' : ''}`}
                        style={{ background: hex }}
                        onClick={() => setLayout((prev) => ({
                          ...prev,
                          [selectedBuilding.id]: { ...selectedShape, color: hex },
                        }))}
                      />
                    ))}
                  </div>
                  <div className="fleet-preset-row">
                    <Button size="sm" onClick={() => applyPresetShape(selectedBuilding.id, Math.max(0, selectedIndex), 'rect')}>Rectangle</Button>
                    <Button size="sm" onClick={() => applyPresetShape(selectedBuilding.id, Math.max(0, selectedIndex), 'l')}>Angle (L)</Button>
                    <Button size="sm" onClick={() => applyPresetShape(selectedBuilding.id, Math.max(0, selectedIndex), 'diag')}>Diagonal</Button>
                  </div>
                  <small className="muted" style={{ display: 'block', marginTop: 6, fontSize: 10.5 }}>
                    Astuce : cliquez sur « + » sur un côté pour ajouter un point, clic droit sur un point pour le retirer.
                  </small>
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
                      await onBuildingsChanged?.()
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
