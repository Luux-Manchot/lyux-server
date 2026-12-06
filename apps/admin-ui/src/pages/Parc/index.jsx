import React, { useCallback, useEffect, useState } from 'react'
import { Button, Toggle } from '../../components.jsx'
import { api } from '../../api/client.js'
import FleetPlan from './components/FleetPlan.jsx'

export default function Parc({ notify, buildings, onCreateBuilding, onBuildingsChanged, navigateBuilding }) {
  const [rooms, setRooms] = useState([])
  const [machines, setMachines] = useState([])
  const [initialLayout, setInitialLayout] = useState({})
  const [enrollment, setEnrollment] = useState(true)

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
          setInitialLayout(res.layout)
        }
      })
      .catch(() => {})
  }, [])

  const handleToggleEnrollment = async (nextValue) => {
    const prev = enrollment
    setEnrollment(nextValue)
    try {
      await api.saveSettings({ enrollment_enabled: nextValue })
      notify(nextValue ? 'Enrôlement des postes activé.' : 'Enrôlement des postes désactivé.', nextValue ? 'success' : 'warning')
    } catch (err) {
      setEnrollment(prev)
      notify(err.message || 'Impossible de modifier le mode d’enrôlement.', 'danger')
    }
  }

  const getBuildingStats = useCallback((b) => {
    const bRooms = rooms.filter((r) => r.buildingId === b.id)
    const roomIds = new Set(bRooms.map((r) => r.id))
    const bMachines = machines.filter((m) => roomIds.has(m.room))
    const offline = bMachines.filter((m) => m.status !== 'online').length
    const pendingUpdates = bMachines.filter((m) => (m.updates || 0) > 0).length
    const online = bMachines.length - offline
    return {
      machinesCount: bMachines.length,
      issues: offline + pendingUpdates,
      cardMeta: `${bRooms.length} s. · ${online}/${bMachines.length} PC`,
      rows: [
        { label: 'Salles', value: bRooms.length },
        { label: 'PC allumés', value: `${online} / ${bMachines.length}` },
        { label: 'Hors ligne', value: offline },
        { label: 'Mises à jour', value: pendingUpdates },
      ],
      chipsTitle: 'Salles du bâtiment',
      chipsEmpty: 'Aucune salle',
      chips: bRooms.map((r) => ({ id: r.id, label: r.id })),
    }
  }, [rooms, machines])

  const handleSaveAll = async (fullLayout, metaUpdates) => {
    await api.saveBuildingsLayout(fullLayout)
    for (const u of metaUpdates) {
      await api.createBuilding({
        id: u.orig.id,
        name: u.name,
        description: u.description,
      })
    }
    if (metaUpdates.length > 0) {
      await onBuildingsChanged?.()
    }
    setInitialLayout(fullLayout)
  }

  const handleDeleteBuilding = async (b) => {
    try {
      await api.deleteBuilding(b.id)
      await onBuildingsChanged?.()
      notify(`Bâtiment ${b.name} supprimé.`, 'info')
    } catch (err) {
      notify(err.message || 'Impossible de supprimer ce bâtiment.', 'danger')
    }
  }

  return (
    <FleetPlan
      title="Plan de l'établissement"
      itemLabelSingular="bâtiment"
      itemLabelPlural="bâtiments"
      emptyIcon="building"
      emptyTitle="Aucun bâtiment"
      emptyDescription="Ajoutez un bâtiment pour commencer votre plan."
      items={buildings}
      initialLayout={initialLayout}
      onSaveAll={handleSaveAll}
      getStats={getBuildingStats}
      onOpenItem={navigateBuilding}
      openItemLabel="Accéder au bâtiment"
      onDeleteItem={handleDeleteBuilding}
      notify={notify}
      nameLabel="Nom du bâtiment"
      namePlaceholder="Ex. Bâtiment A"
      descPlaceholder="Description du bâtiment (optionnel)..."
      clipPrefix="bldg"
      headerActions={
        <>
          <div className="inline-toggle">
            <span>Enrôlement</span>
            <Toggle checked={enrollment} onChange={handleToggleEnrollment} label="Enrôlement des postes" />
          </div>
          <Button size="sm" icon="plus" onClick={onCreateBuilding}>Bâtiment</Button>
        </>
      }
    />
  )
}
