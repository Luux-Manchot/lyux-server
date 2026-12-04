import React, { useEffect, useMemo, useState } from 'react'
import { api } from '../../api/client.js'
import './Utilisateurs.css'
import UsersPanel from './components/UsersPanel.jsx'
import UserModal from './components/UserModal.jsx'
import CsvImportModal from './components/CsvImportModal.jsx'

export default function Utilisateurs({ notify, permissions = {} }) {
  const [users, setUsers] = useState([])
  const [classes, setClasses] = useState([])
  const [machines, setMachines] = useState([])
  const [search, setSearch] = useState('')
  const [roleFilter, setRoleFilter] = useState('all')
  const [showUserModal, setShowUserModal] = useState(false)
  const [showCsvModal, setShowCsvModal] = useState(false)
  const [oneTimeSecret, setOneTimeSecret] = useState(null)
  const canManageUsers = permissions['users.manage'] !== false

  const loadData = () => {
    api.getUsers()
      .then((list) => {
        if (Array.isArray(list)) {
          setUsers(list.map((u, idx) => ({
            id: u.id || `u-${idx}`,
            username: u.username,
            displayName: u.display_name || u.username,
            role: u.effective_role || u.role || 'eleve',
            roles: Array.isArray(u.roles) && u.roles.length > 0 ? u.roles : [u.effective_role || u.role || 'eleve'],
            group: u.classe || '—',
            classe: u.classe || '—',
            groups: u.groups || [],
            room: u.room || '',
            app: u.app || '',
            status: u.status || 'active',
            lastLogin: 'Synchronisé API',
          })))
        }
      })
      .catch(() => {})
    api.getClasses()
      .then((res) => {
        const list = Array.isArray(res) ? res : Object.values(res || {})
        setClasses(list.map((c) => ({
          ...c,
          room: c.room_default || c.room || '—',
          students: c.students_count ?? c.students ?? 0,
        })))
      })
      .catch(() => {})
    api.getMachines()
      .then((list) => {
        if (Array.isArray(list)) setMachines(list)
      })
      .catch(() => {})
  }

  useEffect(() => {
    loadData()
  }, [])

  const filteredUsers = useMemo(() => {
    const term = search.trim().toLowerCase()
    return users.filter((user) => {
      if (roleFilter !== 'all' && user.role !== roleFilter) return false
      return !term || user.username.includes(term) || user.displayName.toLowerCase().includes(term)
    })
  }, [users, search, roleFilter])

  return (
    <>
      <UsersPanel
        notify={notify}
        search={search}
        onSearch={setSearch}
        roleFilter={roleFilter}
        onRoleFilterChange={setRoleFilter}
        rows={filteredUsers}
        classes={classes}
        machines={machines}
        canManage={canManageUsers}
        onUserUpdated={loadData}
        onAddUser={() => setShowUserModal(true)}
        onImportCsv={() => setShowCsvModal(true)}
        oneTimeSecret={oneTimeSecret}
        onClearOneTimeSecret={() => setOneTimeSecret(null)}
      />

      <CsvImportModal
        open={showCsvModal}
        onClose={() => setShowCsvModal(false)}
        onImported={loadData}
        notify={notify}
      />

      <UserModal
        open={showUserModal}
        onClose={() => setShowUserModal(false)}
        onCreated={(created) => {
          if (created?.username && created?.initialPassword) {
            setOneTimeSecret({ username: created.username, password: created.initialPassword })
          }
          loadData()
        }}
        notify={notify}
      />
    </>
  )
}
