import React, { useCallback, useEffect, useState } from 'react'
import { Button, Card } from '../../components.jsx'
import { api } from '../../api/client.js'
import FleetPlan from '../Parc/components/FleetPlan.jsx'
import RoomModal from '../Parc/components/RoomModal.jsx'

export default function ParcBatiment({ building, navigate, notify, onOpenRoom }) {
  const [rooms, setRooms] = useState([])
  const [machines, setMachines] = useState([])
  const [initialLayout, setInitialLayout] = useState({})
  const [showRoomModal, setShowRoomModal] = useState(false)
  const [newRoomName, setNewRoomName] = useState('')

  const loadRooms = useCallback(() => {
    if (!building?.id) return Promise.resolve()
    return api.getRooms(building.id)
      .then((list) => {
        if (Array.isArray(list)) {
          setRooms(list.map((r) => ({ ...r, buildingId: r.building_id || r.buildingId })))
        }
      })
      .catch(() => {})
  }, [building?.id])

  useEffect(() => {
    if (!building?.id) return
    loadRooms()
    api.getMachines()
      .then((list) => {
        if (Array.isArray(list)) setMachines(list)
      })
      .catch(() => {})
    api.getRoomsLayout(building.id)
      .then((res) => {
        if (res?.layout && typeof res.layout === 'object') {
          setInitialLayout(res.layout)
        } else {
          setInitialLayout({})
        }
      })
      .catch(() => {})
  }, [building?.id, loadRooms])

  const getRoomStats = useCallback((r) => {
    const rMachines = machines.filter((m) => m.room === r.id)
    const offline = rMachines.filter((m) => m.status !== 'online').length
    const pendingUpdates = rMachines.filter((m) => (m.updates || 0) > 0).length
    const online = rMachines.length - offline
    return {
      machinesCount: rMachines.length,
      issues: offline + pendingUpdates,
      cardMeta: `${online}/${rMachines.length} PC`,
      rows: [
        { label: 'PC allumés', value: `${online} / ${rMachines.length}` },
        { label: 'Hors ligne', value: offline },
        { label: 'Mises à jour', value: pendingUpdates },
        { label: 'Capacité', value: r.capacity || 24 },
      ],
      chipsTitle: 'Postes de la salle',
      chipsEmpty: 'Aucun poste',
      chips: rMachines.map((m) => ({ id: m.hostname, label: m.hostname })),
    }
  }, [machines])

  const createRoom = async () => {
    const name = newRoomName.trim()
    if (!name || !building?.id) return
    const id = name.replace(/\s+/g, '').toUpperCase()
    try {
      const res = await api.createRoom({
        id,
        name,
        building_id: building.id,
        description: '',
        profile: 'standard',
        capacity: 24,
      })
      const created = res?.room || { id, name, building_id: building.id, description: '', capacity: 24 }
      setRooms((prev) => [...prev, { ...created, buildingId: created.building_id || building.id }])
      setShowRoomModal(false)
      setNewRoomName('')
      notify?.(`Salle ${name} créée.`, 'success')
    } catch (err) {
      notify?.(err.message || 'Erreur lors de la création de la salle.', 'danger')
    }
  }

  const handleSaveAll = async (fullLayout, metaUpdates) => {
    await api.saveRoomsLayout(building.id, fullLayout)
    for (const u of metaUpdates) {
      await api.createRoom({
        id: u.orig.id,
        name: u.name,
        building_id: building.id,
        description: u.description,
        profile: u.orig.profile || 'standard',
        capacity: u.orig.capacity || 24,
        teacher: u.orig.teacher || '',
      })
    }
    if (metaUpdates.length > 0) {
      await loadRooms()
    }
    setInitialLayout(fullLayout)
  }

  const handleDeleteRoom = async (room) => {
    try {
      await api.deleteRoom(room.id)
      setRooms((prev) => prev.filter((r) => r.id !== room.id))
      notify?.(`Salle ${room.name} supprimée.`, 'info')
    } catch (err) {
      notify?.(err.message || 'Impossible de supprimer cette salle.', 'danger')
    }
  }

  if (!building) {
    return (
      <Card title="Bâtiment introuvable">
        <p>Ce bâtiment n’existe pas ou a été supprimé.</p>
        <Button variant="primary" icon="arrowLeft" onClick={() => navigate('fleet')}>Retour au parc</Button>
      </Card>
    )
  }

  return (
    <>
      <FleetPlan
        title={`Plan — ${building.name}`}
        itemLabelSingular="salle"
        itemLabelPlural="salles"
        emptyIcon="door"
        emptyTitle="Aucune salle"
        emptyDescription="Ajoutez une salle pour commencer le plan de ce bâtiment."
        items={rooms}
        initialLayout={initialLayout}
        onSaveAll={handleSaveAll}
        getStats={getRoomStats}
        onOpenItem={onOpenRoom}
        openItemLabel="Accéder à la salle"
        onDeleteItem={handleDeleteRoom}
        notify={notify}
        nameLabel="Nom de la salle"
        namePlaceholder="Ex. C14"
        descPlaceholder="Description de la salle (optionnel)..."
        clipPrefix={`room-${building.id}`}
        headerActions={
          <>
            <Button size="sm" icon="arrowLeft" onClick={() => navigate('fleet')}>Tous les bâtiments</Button>
            <Button size="sm" icon="plus" onClick={() => setShowRoomModal(true)}>Salle</Button>
          </>
        }
      />

      <RoomModal
        open={showRoomModal}
        name={newRoomName}
        onNameChange={setNewRoomName}
        buildingId={building.id}
        onBuildingChange={() => {}}
        buildings={[building]}
        onClose={() => setShowRoomModal(false)}
        onCreate={createRoom}
      />
    </>
  )
}
