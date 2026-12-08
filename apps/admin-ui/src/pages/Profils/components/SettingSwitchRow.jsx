import React from 'react'
import { Toggle } from '../../../components.jsx'

export default function SettingSwitchRow({ title, desc, checked, onChange, disabled }) {
  return (
    <div className="setting-switch-row">
      <div className="setting-switch-info">
        <span className="setting-switch-title">{title}</span>
        {desc && <span className="setting-switch-desc">{desc}</span>}
      </div>
      <Toggle checked={checked} onChange={onChange} label={title} disabled={disabled} />
    </div>
  )
}
