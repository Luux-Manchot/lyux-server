import React, { useCallback, useEffect, useState } from 'react'
import { api } from '../../api/client.js'
import './Classes.css'
import ClassesPanel from './components/ClassesPanel.jsx'

export default function Classes({ notify, permissions = {} }) {
  const [tags, setTags] = useState([])
  const [users, setUsers] = useState([])
  const canManage = permissions['users.manage'] !== false

  const loadData = useCallback(() => {
    api.getTags()
      .then((res) => {
        setTags(Array.isArray(res) ? res : [])
      })
      .catch(() => {})

    api.getUsers()
      .then((res) => {
        const list = Array.isArray(res) ? res : (Array.isArray(res?.users) ? res.users : [])
        setUsers(list)
      })
      .catch(() => {})
  }, [])

  useEffect(() => {
    loadData()
  }, [loadData])

  return (
    <ClassesPanel
      tags={tags}
      users={users}
      canManage={canManage}
      onRefresh={loadData}
      notify={notify}
    />
  )
}
