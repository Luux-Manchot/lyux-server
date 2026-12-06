import React, { useEffect, useMemo, useState } from 'react'
import { api } from '../../api/client.js'
import './Utilisateurs.css'
import UsersPanel from './components/UsersPanel.jsx'
import UserModal from './components/UserModal.jsx'
import CsvImportModal from './components/CsvImportModal.jsx'
import TagsModal from './components/TagsModal.jsx'
import { ROLE_LABELS } from './components/constants.js'

const normalizeText = (value) => String(value || '')
  .normalize('NFD')
  .replace(/[\u0300-\u036f]/g, '')
  .toLowerCase()
  .trim()

export default function Utilisateurs({ notify, permissions = {}, initialRoleFilter = null, onConsumeRoleFilter }) {
  const [users, setUsers] = useState([])
  const [tags, setTags] = useState([])
  const [machines, setMachines] = useState([])
  const [search, setSearch] = useState('')
  const [roleFilter, setRoleFilter] = useState(initialRoleFilter || 'all')
  const [tagFilter, setTagFilter] = useState('all')
  const [sortBy, setSortBy] = useState('name-asc')
  const [groupBy, setGroupBy] = useState('none')
  const [showUserModal, setShowUserModal] = useState(false)
  const [showCsvModal, setShowCsvModal] = useState(false)
  const [showTagsModal, setShowTagsModal] = useState(false)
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
            roleName: u.effective_role_name || ROLE_LABELS[u.effective_role || u.role] || u.role || 'Élève',
            roles: Array.isArray(u.roles) && u.roles.length > 0 ? u.roles : [u.effective_role || u.role || 'eleve'],
            groups: Array.isArray(u.groups) ? u.groups : [],
            room: u.room || '',
            app: u.app || '',
            status: u.status || 'active',
            is_supreme: Boolean(u.is_supreme),
            lastLogin: 'Synchronisé API',
          })))
        }
      })
      .catch(() => {})
    api.getTags()
      .then((list) => {
        if (Array.isArray(list)) setTags(list)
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

  useEffect(() => {
    if (initialRoleFilter) {
      setRoleFilter(initialRoleFilter)
      onConsumeRoleFilter?.()
    }
  }, [initialRoleFilter, onConsumeRoleFilter])

  const filteredUsers = useMemo(() => {
    const term = normalizeText(search)
    const filtered = users.filter((user) => {
      if (roleFilter !== 'all' && user.role !== roleFilter && !(user.roles || []).includes(roleFilter)) {
        return false
      }
      if (tagFilter === '__none__' && user.groups.length > 0) {
        return false
      }
      if (tagFilter !== 'all' && tagFilter !== '__none__' && !user.groups.some((g) => g.toLowerCase() === tagFilter.toLowerCase())) {
        return false
      }
      if (!term) return true
      const haystack = normalizeText([
        user.username,
        user.displayName,
        user.role,
        user.roleName,
        ...(user.groups || []),
      ].join(' '))
      return haystack.includes(term)
    })

    const sorted = [...filtered]
    sorted.sort((a, b) => {
      if (sortBy === 'name-desc') {
        return (b.displayName || b.username).localeCompare(a.displayName || a.username, 'fr', { sensitivity: 'base' })
      }
      if (sortBy === 'username-asc') {
        return a.username.localeCompare(b.username, 'fr', { sensitivity: 'base' })
      }
      if (sortBy === 'role') {
        const cmp = (a.roleName || a.role).localeCompare(b.roleName || b.role, 'fr', { sensitivity: 'base' })
        return cmp !== 0 ? cmp : (a.displayName || a.username).localeCompare(b.displayName || b.username, 'fr', { sensitivity: 'base' })
      }
      return (a.displayName || a.username).localeCompare(b.displayName || b.username, 'fr', { sensitivity: 'base' })
    })
    return sorted
  }, [users, search, roleFilter, tagFilter, sortBy])

  return (
    <>
      <UsersPanel
        notify={notify}
        search={search}
        onSearch={setSearch}
        roleFilter={roleFilter}
        onRoleFilterChange={setRoleFilter}
        tagFilter={tagFilter}
        onTagFilterChange={setTagFilter}
        sortBy={sortBy}
        onSortByChange={setSortBy}
        groupBy={groupBy}
        onGroupByChange={setGroupBy}
        rows={filteredUsers}
        allUsers={users}
        tags={tags}
        machines={machines}
        canManage={canManageUsers}
        onUserUpdated={loadData}
        onAddUser={() => setShowUserModal(true)}
        onImportCsv={() => setShowCsvModal(true)}
        onManageTags={() => setShowTagsModal(true)}
        oneTimeSecret={oneTimeSecret}
        onClearOneTimeSecret={() => setOneTimeSecret(null)}
      />

      <CsvImportModal
        open={showCsvModal}
        onClose={() => setShowCsvModal(false)}
        onImported={loadData}
        notify={notify}
      />

      <TagsModal
        open={showTagsModal}
        onClose={() => setShowTagsModal(false)}
        tags={tags}
        canManage={canManageUsers}
        onRefresh={loadData}
        onFilterByTag={(tagName) => setTagFilter(tagName)}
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
