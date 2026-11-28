import React, { useEffect, useState } from 'react'
import { Button, PageActions } from '../../components.jsx'
import { api } from '../../api/client.js'
import './Classes.css'
import ClassesPanel from './components/ClassesPanel.jsx'
import ClassModal from './components/ClassModal.jsx'

export default function Classes({ notify, permissions = {} }) {
  const [classes, setClasses] = useState([])
  const [showClassModal, setShowClassModal] = useState(false)
  const canManage = permissions['users.manage'] !== false

  const loadClasses = () => {
    api.getClasses()
      .then((res) => {
        const list = Array.isArray(res) ? res : Object.values(res || {})
        setClasses(list.map((item) => ({
          ...item,
          room: item.room_default || item.room || '—',
          students: item.students_count ?? item.students ?? 0,
        })))
      })
      .catch(() => {})
  }

  useEffect(() => {
    loadClasses()
  }, [])

  return (
    <>
      {canManage && (
        <PageActions>
          <Button variant="primary" size="sm" icon="plus" onClick={() => setShowClassModal(true)}>
            Nouvelle classe
          </Button>
        </PageActions>
      )}

      <ClassesPanel classes={classes} notify={notify} />

      <ClassModal
        open={showClassModal}
        onClose={() => setShowClassModal(false)}
        onCreated={loadClasses}
        notify={notify}
      />
    </>
  )
}
