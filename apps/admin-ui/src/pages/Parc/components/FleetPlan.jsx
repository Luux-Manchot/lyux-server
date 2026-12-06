import React, { useEffect, useMemo, useRef, useState } from 'react'
import { Badge, Button, Card, EmptyState, IconButton } from '../../../components.jsx'
import '../Parc.css'

export const CELL = 16

export const PRESET_COLORS = [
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

function normalizeShape(entry, idx) {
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

/**
 * Shared 2D customizable polygon plan and detail panel for buildings or rooms.
 */
export default function FleetPlan({
  title,
  itemLabelSingular,
  itemLabelPlural,
  emptyIcon,
  emptyTitle,
  emptyDescription,
  items,
  initialLayout,
  onSaveAll,
  getStats,
  headerActions,
  onOpenItem,
  openItemLabel,
  onDeleteItem,
  notify,
  nameLabel,
  namePlaceholder,
  descPlaceholder,
  clipPrefix = 'fleet',
}) {
  const [layout, setLayout] = useState({})
  const [savedLayout, setSavedLayout] = useState({})
  const [editMode, setEditMode] = useState(false)
  const [selectedId, setSelectedId] = useState(null)
  const [drafts, setDrafts] = useState({})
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
    if (!editMode && initialLayout && typeof initialLayout === 'object') {
      setLayout(initialLayout)
      setSavedLayout(initialLayout)
    }
  }, [initialLayout, editMode])

  useEffect(() => {
    if (items.length > 0 && !items.some((it) => it.id === selectedId)) {
      setSelectedId(items[0].id)
    }
  }, [items, selectedId])

  const cols = Math.max(24, Math.floor(canvasSize.width / CELL))
  const rows = Math.max(16, Math.floor(canvasSize.height / CELL))

  const getShape = (itemId, idx) => normalizeShape(layout[itemId], idx)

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

  const startDrag = (e, itemId, idx, mode, vertexIndex = null) => {
    if (!editMode) return
    e.stopPropagation()
    e.preventDefault()
    setSelectedId(itemId)
    dragRef.current = {
      id: itemId,
      mode,
      vertexIndex,
      startX: e.clientX,
      startY: e.clientY,
      origin: getShape(itemId, idx),
    }
  }

  const insertEdgePoint = (itemId, idx, edgeIndex) => {
    const shape = getShape(itemId, idx)
    const p1 = shape.points[edgeIndex]
    const p2 = shape.points[(edgeIndex + 1) % shape.points.length]
    const mid = { x: Math.round((p1.x + p2.x) / 2), y: Math.round((p1.y + p2.y) / 2) }
    const nextPts = [...shape.points]
    nextPts.splice(edgeIndex + 1, 0, mid)
    setLayout((prev) => ({ ...prev, [itemId]: { ...shape, points: nextPts } }))
  }

  const removeVertex = (itemId, idx, vertexIndex) => {
    const shape = getShape(itemId, idx)
    if (shape.points.length <= 3) {
      notify(`Un ${itemLabelSingular} doit conserver au moins 3 points.`, 'warning')
      return
    }
    const nextPts = shape.points.filter((_, i) => i !== vertexIndex)
    setLayout((prev) => ({ ...prev, [itemId]: { ...shape, points: nextPts } }))
  }

  const applyPresetShape = (itemId, idx, preset) => {
    const shape = getShape(itemId, idx)
    const b = polygonBounds(shape.points)
    const w = Math.max(6, b.w)
    const h = Math.max(4, b.h)
    const x = Math.min(cols - w, Math.max(0, b.minX))
    const y = Math.min(rows - h, Math.max(0, b.minY))
    const nextPts = preset === 'l'
      ? lShapePoints(x, y, w, h)
      : (preset === 'diag' ? diagonalPoints(x, y, w, h) : rectToPoints(x, y, w, h))
    setLayout((prev) => ({ ...prev, [itemId]: { ...shape, points: nextPts } }))
  }

  const handleSaveLayout = async () => {
    const full = {}
    items.forEach((it, idx) => {
      full[it.id] = getShape(it.id, idx)
    })
    const metaUpdates = Object.entries(drafts)
      .map(([id, draft]) => {
        const orig = items.find((it) => it.id === id)
        if (!orig) return null
        const nextName = draft.name.trim() || orig.name
        const nextDesc = draft.description.trim()
        if (nextName === orig.name && nextDesc === (orig.description || '')) return null
        return { orig, name: nextName, description: nextDesc }
      })
      .filter(Boolean)

    try {
      await onSaveAll(full, metaUpdates)
      setLayout(full)
      setSavedLayout(full)
      setDrafts({})
      setEditMode(false)
      notify(`Plan des ${itemLabelPlural} enregistré.`, 'success')
    } catch (err) {
      notify(err.message || 'Impossible de sauvegarder le plan.', 'danger')
    }
  }

  const handleCancelEdit = () => {
    setLayout(savedLayout)
    setDrafts({})
    setEditMode(false)
  }

  const selectedIndex = items.findIndex((it) => it.id === selectedId)
  const selectedItem = selectedIndex >= 0 ? items[selectedIndex] : items[0] || null
  const selectedStats = useMemo(
    () => (selectedItem ? getStats(selectedItem) : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [selectedItem, getStats]
  )
  const selectedShape = selectedItem ? getShape(selectedItem.id, Math.max(0, selectedIndex)) : null

  return (
    <div className="fleet-split">
      <Card
        title={title}
        subtitle={
          editMode
            ? `Glissez les ${itemLabelPlural} ou déplacez les points pour créer des angles et diagonales`
            : `${items.length} ${itemLabelSingular}(s)`
        }
        actions={
          <div className="fleet-header-actions">
            {headerActions}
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
          {items.length === 0 ? (
            <EmptyState icon={emptyIcon} title={emptyTitle} description={emptyDescription} compact />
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
                  {items.map((it, idx) => {
                    const shape = getShape(it.id, idx)
                    const pxPts = shape.points.map((p) => ({ x: p.x * CELL, y: p.y * CELL }))
                    const d = roundedPolygonPath(pxPts, 9)
                    return (
                      <clipPath id={`${clipPrefix}-clip-${it.id}`} key={`clip-${it.id}`}>
                        <path d={d} />
                      </clipPath>
                    )
                  })}
                </defs>
                {items.map((it, idx) => {
                  const shape = getShape(it.id, idx)
                  const isSel = selectedItem?.id === it.id
                  const pxPts = shape.points.map((p) => ({ x: p.x * CELL, y: p.y * CELL }))
                  const d = roundedPolygonPath(pxPts, 9)
                  const bounds = polygonBounds(shape.points)
                  return (
                    <g key={it.id}>
                      <path
                        d={d}
                        className={`fleet-polygon ${isSel ? 'selected' : ''} ${editMode ? 'editable' : ''}`}
                        style={{
                          '--block-color': shape.color,
                          stroke: isSel ? shape.color : 'var(--border-strong)',
                          strokeWidth: isSel ? 2 : 1,
                        }}
                        onPointerDown={(e) => startDrag(e, it.id, idx, 'move')}
                        onClick={(e) => {
                          e.stopPropagation()
                          setSelectedId(it.id)
                        }}
                        onDoubleClick={() => !editMode && onOpenItem(it)}
                      />
                      <rect
                        x={bounds.minX * CELL}
                        y={bounds.minY * CELL}
                        width={bounds.w * CELL}
                        height={5}
                        fill={shape.color}
                        clipPath={`url(#${clipPrefix}-clip-${it.id})`}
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
                              insertEdgePoint(it.id, idx, eIdx)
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
                          onPointerDown={(e) => startDrag(e, it.id, idx, 'vertex', vIdx)}
                          onContextMenu={(e) => {
                            e.preventDefault()
                            e.stopPropagation()
                            removeVertex(it.id, idx, vIdx)
                          }}
                        >
                          <title>Glisser pour déplacer · Clic droit pour supprimer</title>
                        </circle>
                      ))}
                    </g>
                  )
                })}
              </svg>

              {items.map((it, idx) => {
                const shape = getShape(it.id, idx)
                const stats = getStats(it)
                const bounds = polygonBounds(shape.points)
                const center = polygonCenter(shape.points)
                const pad = 6
                return (
                  <div
                    key={`lbl-${it.id}`}
                    className={`fleet-label-card ${editMode ? 'is-editing' : ''}`}
                    style={{
                      left: bounds.minX * CELL + pad,
                      top: bounds.minY * CELL + 7,
                      width: Math.max(40, bounds.w * CELL - pad * 2),
                      height: Math.max(30, bounds.h * CELL - 12),
                      transformOrigin: `${center.x}px ${center.y}px`,
                    }}
                  >
                    <div className="fleet-label-head">
                      <span className={`fleet-dot ${stats.issues > 0 ? 'warn' : (stats.machinesCount > 0 ? 'ok' : 'idle')}`} />
                      <strong>{it.name}</strong>
                    </div>
                    <small>{stats.cardMeta}</small>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </Card>

      <Card
        title={selectedItem ? (editMode ? (drafts[selectedItem.id]?.name ?? selectedItem.name) : selectedItem.name) : `Détails`}
        subtitle={selectedItem ? ((editMode ? (drafts[selectedItem.id]?.description ?? selectedItem.description) : selectedItem.description) || selectedItem.id) : `Sélectionnez un ${itemLabelSingular}`}
      >
        {!selectedItem || !selectedStats ? (
          <EmptyState icon={emptyIcon} title={`Aucun ${itemLabelSingular} sélectionné`} description="Cliquez sur une zone du plan pour voir ses informations." compact />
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
              {selectedStats.rows.map((row) => (
                <div className="info-row" key={row.label}>
                  <span className="info-label">{row.label}</span>
                  <span className="info-value">{row.value}</span>
                </div>
              ))}
            </div>

            {editMode && selectedShape && (
              <div className="fleet-color-section">
                <div className="fleet-edit-fields">
                  <label className="fleet-edit-field">
                    <span className="info-label">{nameLabel}</span>
                    <input
                      type="text"
                      className="fleet-edit-input"
                      value={drafts[selectedItem.id]?.name ?? selectedItem.name ?? ''}
                      placeholder={namePlaceholder}
                      onChange={(e) => {
                        const value = e.target.value
                        setDrafts((prev) => ({
                          ...prev,
                          [selectedItem.id]: {
                            name: value,
                            description: prev[selectedItem.id]?.description ?? selectedItem.description ?? '',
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
                      value={drafts[selectedItem.id]?.description ?? selectedItem.description ?? ''}
                      placeholder={descPlaceholder}
                      onChange={(e) => {
                        const value = e.target.value
                        setDrafts((prev) => ({
                          ...prev,
                          [selectedItem.id]: {
                            name: prev[selectedItem.id]?.name ?? selectedItem.name ?? '',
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
                      [selectedItem.id]: { ...selectedShape, color: e.target.value },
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
                        [selectedItem.id]: { ...selectedShape, color: hex },
                      }))}
                    />
                  ))}
                </div>
                <div className="fleet-preset-row">
                  <Button size="sm" onClick={() => applyPresetShape(selectedItem.id, Math.max(0, selectedIndex), 'rect')}>Rectangle</Button>
                  <Button size="sm" onClick={() => applyPresetShape(selectedItem.id, Math.max(0, selectedIndex), 'l')}>Angle (L)</Button>
                  <Button size="sm" onClick={() => applyPresetShape(selectedItem.id, Math.max(0, selectedIndex), 'diag')}>Diagonal</Button>
                </div>
                <small className="muted" style={{ display: 'block', marginTop: 6, fontSize: 10.5 }}>
                  Astuce : cliquez sur « + » sur un côté pour ajouter un point, clic droit sur un point pour le retirer.
                </small>
              </div>
            )}

            <div className="fleet-rooms-preview">
              <span className="info-label">{selectedStats.chipsTitle}</span>
              <div className="group-chips" style={{ marginTop: 6 }}>
                {selectedStats.chips.length === 0 ? (
                  <span className="muted" style={{ fontSize: 11.5 }}>{selectedStats.chipsEmpty}</span>
                ) : (
                  selectedStats.chips.map((c) => (
                    <span className="group-chip" key={c.id}>{c.label}</span>
                  ))
                )}
              </div>
            </div>

            <div className="fleet-detail-actions">
              <Button variant="primary" icon="chevronRight" onClick={() => onOpenItem(selectedItem)}>
                {openItemLabel}
              </Button>
              <IconButton
                icon="trash"
                tone="danger"
                label={`Supprimer ${selectedItem.name}`}
                onClick={() => onDeleteItem(selectedItem)}
              />
            </div>
          </div>
        )}
      </Card>
    </div>
  )
}
