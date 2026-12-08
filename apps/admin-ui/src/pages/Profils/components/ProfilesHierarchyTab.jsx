import React from 'react'
import { Badge, Button, Card, FormField, IconButton, Modal, PageActions, Select, Toggle } from '../../../components.jsx'
import { SCOPE_LABELS, SYSTEM_PROFILE_IDS } from '../constants.js'

export default function ProfilesHierarchyTab({ assignTarget, assignType, assignments, auditLog, canManage, editKiosk, editName, editPackages, editTheme, filteredPackages, handleAssign, handleCreateProfile, handleDeleteProfile, handlePilot, handlePreview, handleReset, handleSave, handleUnassign, machines, newDesc, newId, newName, newScope, pilotTarget, pkgSearch, preview, profiles, saving, selected, selectedId, setAssignTarget, setAssignType, setEditKiosk, setEditName, setEditTheme, setNewDesc, setNewId, setNewName, setNewScope, setPilotTarget, setPkgSearch, setSelectedId, setShowNewModal, showNewModal, targetOptions, themes, togglePackage }) {
  return (
        <>
          <PageActions>
            {canManage && (
              <Button icon="plus" onClick={() => setShowNewModal(true)}>Nouveau profil</Button>
            )}
            <Button icon="eye" onClick={handlePreview} disabled={!selected}>Prévisualiser l’impact</Button>
            {canManage && selected && SYSTEM_PROFILE_IDS.has(selected.id) && (
              <Button icon="refresh" onClick={handleReset}>Revenir par défaut</Button>
            )}
            {canManage && selected && (
              <Button variant="primary" icon="save" disabled={saving} onClick={handleSave}>
                Publier le profil
              </Button>
            )}
          </PageActions>

          <div className="grid-1-2">
            <Card title="Profils globaux lycée" subtitle={`${profiles.length} profil(s) · valables dans tout l’établissement`}>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {profiles.map((prof) => {
                  const active = prof.id === selectedId
                  const swatch = THEME_SWATCHES[prof.desktop_theme] || '#0284c7'
                  return (
                    <div
                      key={prof.id}
                      role="button"
                      tabIndex={0}
                      onClick={() => setSelectedId(prof.id)}
                      onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setSelectedId(prof.id) } }}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 10,
                        padding: '10px 12px',
                        borderRadius: 6,
                        cursor: 'pointer',
                        border: active ? '1px solid var(--brand)' : '1px solid var(--border)',
                        background: active ? 'rgba(2, 132, 199, 0.08)' : 'transparent',
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
                        <span style={{ width: 12, height: 12, borderRadius: 3, background: swatch, flexShrink: 0, border: '1px solid rgba(0,0,0,.15)' }} />
                        <div style={{ minWidth: 0 }}>
                          <div style={{ fontWeight: 600, fontSize: 13 }}>{prof.name}</div>
                          <small className="muted">{(prof.packages || []).length} paquet(s) · {prof.kiosk_locked ? 'Kiosk' : 'Standard'}</small>
                        </div>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }} onClick={(e) => e.stopPropagation()}>
                        <Badge tone="brand">{SCOPE_LABELS[prof.scope] || prof.scope}</Badge>
                        {canManage && !SYSTEM_PROFILE_IDS.has(prof.id) && (
                          <IconButton icon="trash" label={`Supprimer ${prof.name}`} onClick={() => handleDeleteProfile(prof)} />
                        )}
                      </div>
                    </div>
                  )
                })}
              </div>
            </Card>

            <Card
              title={selected ? `Configuration — ${selected.name}` : 'Sélectionnez un profil'}
              subtitle={selected?.description || 'Catalogue signé uniquement (aucun script ni URL libre)'}
            >
              {selected && (
                <div className="form-stack">
                  <div className="form-grid">
                    <FormField label="Nom affiché">
                      <input value={editName} disabled={!canManage} onChange={(e) => setEditName(e.target.value)} />
                    </FormField>
                    <FormField label="Thème KDE approuvé">
                      <Select
                        value={editTheme}
                        onChange={setEditTheme}
                        options={themes.map((t) => ({ value: t.id, label: t.name }))}
                      />
                    </FormField>
                  </div>

                  <SettingSwitchRow
                    title="Verrouillage Kiosk pour ce profil"
                    desc={editKiosk ? 'Bureau verrouillé (adapté aux profils élèves)' : 'Bureau standard modifiable par l’utilisateur'}
                    checked={editKiosk}
                    onChange={setEditKiosk}
                    disabled={!canManage}
                  />

                  <FormField label={`Applications du catalogue signé (${editPackages.length} sélectionnée(s))`}>
                    <input
                      value={pkgSearch}
                      onChange={(e) => setPkgSearch(e.target.value)}
                      placeholder="Filtrer les paquets (ex. thonny, veyon, gimp)…"
                      style={{ marginBottom: 8 }}
                    />
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                      {filteredPackages.map((pkg) => {
                        const checked = editPackages.includes(pkg)
                        return (
                          <button
                            key={pkg}
                            type="button"
                            disabled={!canManage}
                            onClick={() => togglePackage(pkg)}
                            className={`btn btn-sm ${checked ? 'btn-primary' : ''}`}
                            style={{ fontFamily: 'monospace', fontSize: 12 }}
                          >
                            {checked ? '✓ ' : '+ '}{pkg}
                          </button>
                        )
                      })}
                    </div>
                  </FormField>

                  {preview && (
                    <div className="note-box" style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 4 }}>
                      <strong>Portée estimée : {preview.scope_label}</strong>
                      <span>
                        {preview.affected_count} cible(s) · Thème : <code>{preview.desktop_theme}</code> · {preview.packages.length} paquet(s) · {preview.kiosk_locked ? 'Kiosk verrouillé' : 'Standard'}
                      </span>
                    </div>
                  )}

                  {canManage && machines.length > 0 && (
                    <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 10, paddingTop: 10, borderTop: '1px solid var(--border)' }}>
                      <span style={{ fontSize: 12, fontWeight: 600 }}>Test pilote :</span>
                      <Select
                        value={pilotTarget}
                        onChange={setPilotTarget}
                        options={machines.map((m) => ({ value: m.hostname, label: `${m.hostname} (${m.ip || '—'})` }))}
                      />
                      <Button size="sm" icon="monitor" onClick={handlePilot}>Appliquer sur ce poste pilote</Button>
                    </div>
                  )}
                </div>
              )}
            </Card>
          </div>

          <div className="grid-1-1" style={{ marginTop: 16 }}>
            <Card title="Affectations actives" subtitle="Couches : global → établissement → rôle → classe → utilisateur → poste">
              {canManage && selected && (
                <div style={{ display: 'flex', gap: 8, marginBottom: 12, flexWrap: 'wrap', alignItems: 'center' }}>
                  <Select
                    value={assignType}
                    onChange={setAssignType}
                    options={[
                      { value: 'global', label: 'Tout le lycée' },
                      { value: 'role', label: 'Rôle' },
                      { value: 'group', label: 'Classe / Groupe' },
                      { value: 'user', label: 'Utilisateur' },
                      { value: 'machine', label: 'Poste réel' },
                    ]}
                  />
                  <Select
                    value={assignTarget}
                    onChange={setAssignTarget}
                    options={targetOptions.length > 0 ? targetOptions : [{ value: '', label: 'Aucune cible disponible' }]}
                  />
                  <Button size="sm" variant="primary" disabled={!assignTarget} onClick={handleAssign}>Affecter</Button>
                </div>
              )}
              <div className="stacked">
                {assignments.map((a, idx) => (
                  <div className="key-value" key={`${a.target_type}-${a.target_id}-${idx}`}>
                    <span className="key-label">
                      <strong>{SCOPE_LABELS[a.target_type] || a.target_type}</strong> · {a.target_id}
                    </span>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <Badge tone="brand">{a.profile_id}</Badge>
                      {canManage && a.target_type !== 'global' && (
                        <IconButton icon="trash" label="Retirer l’affectation" onClick={() => handleUnassign(a)} />
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </Card>

            <Card title="Journal d’audit des profils" subtitle="Modifications, tests pilotes et restaurations">
              {auditLog.length === 0 ? (
                <p className="muted">Aucune modification enregistrée dans cette session.</p>
              ) : (
                <div className="stacked">
                  {auditLog.slice(0, 10).map((entry, idx) => (
                    <div className="key-value" key={`${entry.timestamp}-${idx}`}>
                      <span className="key-label">{entry.timestamp} · {entry.actor} · <strong>{entry.profile_id}</strong></span>
                      <span className="mono">{entry.detail}</span>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>

          <Modal
            open={showNewModal}
            title="Créer un profil global"
            onClose={() => setShowNewModal(false)}
            footer={
              <>
                <Button onClick={() => setShowNewModal(false)}>Annuler</Button>
                <Button variant="primary" icon="check" onClick={handleCreateProfile}>Créer le profil</Button>
              </>
            }
          >
            <div className="form-stack">
              <FormField label="Identifiant technique" hint="Lettres minuscules, chiffres et tirets (ex. labo-svt)">
                <input value={newId} onChange={(e) => setNewId(e.target.value)} placeholder="Ex. labo-svt" />
              </FormField>
              <FormField label="Nom du profil">
                <input value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Ex. Laboratoire SVT" />
              </FormField>
              <FormField label="Portée par défaut">
                <Select
                  value={newScope}
                  onChange={setNewScope}
                  options={[
                    { value: 'group', label: 'Classe / Groupe' },
                    { value: 'role', label: 'Rôle' },
                    { value: 'user', label: 'Utilisateur' },
                    { value: 'machine', label: 'Poste spécifique' },
                  ]}
                />
              </FormField>
              <FormField label="Description">
                <textarea rows={2} value={newDesc} onChange={(e) => setNewDesc(e.target.value)} placeholder="Usage pédagogique ou technique…" />
              </FormField>
            </div>
          </Modal>
        </>
  )
}
