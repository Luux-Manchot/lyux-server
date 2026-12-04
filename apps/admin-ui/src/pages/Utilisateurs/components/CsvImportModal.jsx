import React, { useState } from 'react'
import { Button, FormField, Modal } from '../../../components.jsx'
import { api } from '../../../api/client.js'

export default function CsvImportModal({ open, onClose, onImported, notify }) {
  const [csvText, setCsvText] = useState('')
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)

  const handleFileChange = (event) => {
    const file = event.target.files?.[0]
    if (!file) return
    const reader = new FileReader()
    reader.onload = () => setCsvText(String(reader.result || ''))
    reader.readAsText(file, 'UTF-8')
  }

  const runImport = async (dryRun) => {
    if (!csvText.trim()) {
      notify('Sélectionnez un fichier CSV ou collez son contenu.', 'warning')
      return
    }
    setLoading(true)
    try {
      const res = await api.importUsersCsv(csvText, dryRun)
      setResult({ ...res, dryRun })
      if (!dryRun) {
        notify(`${res.count || 0} compte(s) importé(s) avec mot de passe aléatoire.`, 'success')
        if (onImported) onImported()
      }
    } catch (err) {
      notify(err.message || 'Erreur lors de l’import CSV.', 'danger')
    } finally {
      setLoading(false)
    }
  }

  const downloadPasswordsCsv = () => {
    const rows = result?.imported || []
    if (!rows.length) return
    const header = 'Identifiant;Nom complet;Rôle;Classe;Mot de passe initial'
    const lines = rows.map((u) => [u.username, u.display_name, u.role, u.classe, u.initial_password || u.password].join(';'))
    const blob = new Blob(['\ufeff' + [header, ...lines].join('\n')], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `lyux-identifiants-${new Date().toISOString().slice(0, 10)}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  const printSheets = () => {
    const rows = result?.imported || []
    if (!rows.length) return
    const win = window.open('', '_blank', 'width=800,height=600')
    if (!win) return
    const esc = (s) => String(s || '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
    const cards = rows.map((u) => `
      <div style="border:1px dashed #64748b;padding:12px;margin:8px 0;page-break-inside:avoid;font-family:sans-serif;">
        <strong>${esc(u.display_name)}</strong> — Classe : <strong>${esc(u.classe)}</strong> (${esc(u.role)})<br/>
        Identifiant : <code>${esc(u.username)}</code><br/>
        Mot de passe initial : <code>${esc(u.initial_password || u.password)}</code>
      </div>
    `).join('')
    win.document.write(`<!doctype html><html><head><title>Fiches LyuX</title></head><body><h2>Fiches de connexion LyuX</h2>${cards}</body></html>`)
    win.document.close()
    win.print()
  }

  const handleClose = () => {
    setResult(null)
    setCsvText('')
    onClose()
  }

  return (
    <Modal
      open={open}
      title="Importer une liste d’utilisateurs (CSV Pronote / SIECLE)"
      subtitle="Séparateur virgule (,) ou point-virgule (;). Mot de passe aléatoire généré par compte."
      onClose={handleClose}
      footer={
        <>
          <Button onClick={handleClose}>Fermer</Button>
          {!result || result.dryRun ? (
            <>
              <Button disabled={loading} onClick={() => runImport(true)}>Prévisualiser</Button>
              <Button variant="primary" icon="check" disabled={loading} onClick={() => runImport(false)}>Importer et créer</Button>
            </>
          ) : (
            <>
              <Button icon="download" onClick={downloadPasswordsCsv}>Télécharger CSV (mdp)</Button>
              <Button variant="primary" icon="file" onClick={printSheets}>Imprimer les fiches</Button>
            </>
          )}
        </>
      }
    >
      {!result || result.dryRun ? (
        <div className="form-grid">
          <FormField label="Fichier CSV (Pronote / SIECLE / ENT)">
            <input type="file" accept=".csv,text/csv" onChange={handleFileChange} />
          </FormField>
          <FormField label="Contenu CSV" hint="Colonnes reconnues : nom, prenom, role, classe, sous_groupe">
            <textarea
              rows={6}
              value={csvText}
              onChange={(e) => setCsvText(e.target.value)}
              placeholder={'nom;prenom;role;classe\nDupont;Camille;eleve;1G1'}
              style={{ width: '100%', fontFamily: 'monospace', fontSize: '12px' }}
            />
          </FormField>
          {result?.dryRun && (
            <p className="modal-note">
              Aperçu : <strong>{result.count}</strong> compte(s) détecté(s) et prêt(s) à être créés.
            </p>
          )}
        </div>
      ) : (
        <div>
          <p className="modal-note">
            <strong>{result.count}</strong> compte(s) créé(s). Téléchargez ou imprimez les mots de passe initiaux maintenant (non réaffichables après fermeture).
          </p>
          <div style={{ maxHeight: 260, overflowY: 'auto', fontSize: '12px' }}>
            {result.imported.map((u) => (
              <div key={u.username} style={{ display: 'flex', justifyContent: 'space-between', padding: '4px 0', borderBottom: '1px solid #e2e8f0' }}>
                <span><strong>{u.username}</strong> ({u.classe})</span>
                <code>{u.initial_password || u.password}</code>
              </div>
            ))}
          </div>
        </div>
      )}
    </Modal>
  )
}
