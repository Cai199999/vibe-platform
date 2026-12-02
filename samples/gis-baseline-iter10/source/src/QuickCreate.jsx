import { useState } from 'react'

const overlayStyle = {
  position: 'fixed',
  inset: 0,
  background: 'rgba(15, 23, 42, 0.55)',
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  zIndex: 60,
}
const panelStyle = {
  width: 'min(480px, 92vw)',
  maxHeight: '86vh',
  overflow: 'auto',
  background: '#fff',
  borderRadius: 14,
  padding: 20,
  boxShadow: '0 24px 60px rgba(15, 23, 42, 0.28)',
}
const inputStyle = {
  width: '100%',
  padding: '8px 10px',
  border: '1px solid #cbd5e1',
  borderRadius: 8,
}

export default function QuickCreate({ endpoint, fields = [] }) {
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  if (!endpoint) return null

  const submit = async (event) => {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setError('')
    const form = event.currentTarget
    const payload = {}
    new FormData(form).forEach((value, key) => {
      if (typeof value === 'string' && value) payload[key] = value
    })
    try {
      const response = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (!response.ok) throw new Error(`HTTP ${response.status}`)
      window.dispatchEvent(
        new CustomEvent('vibe-action-success', { detail: { endpoint } }),
      )
      form.reset()
      setOpen(false)
    } catch (cause) {
      setError(String(cause))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div data-quick-create data-endpoint={endpoint} style={{ margin: '12px 0' }}>
      <button
        type="button"
        onClick={() => setOpen(true)}
        style={{
          padding: '8px 14px',
          border: '1px solid #2563eb',
          borderRadius: 8,
          background: '#2563eb',
          color: '#fff',
          fontWeight: 600,
          cursor: 'pointer',
        }}
      >
        ＋ 新增
      </button>
      {open && (
        <div style={overlayStyle} role="presentation" onClick={() => setOpen(false)}>
          <div
            style={panelStyle}
            role="dialog"
            aria-modal="true"
            onClick={(event) => event.stopPropagation()}
          >
            <h3 style={{ marginTop: 0 }}>新增记录</h3>
            <form onSubmit={submit} style={{ display: 'grid', gap: 10 }}>
              {fields.map((field) => (
                <label key={field} style={{ display: 'grid', gap: 4 }}>
                  <span style={{ fontSize: 12, color: '#475569' }}>{field}</span>
                  <input name={field} placeholder={`请输入${field}`} style={inputStyle} />
                </label>
              ))}
              {error && <p style={{ color: '#b91c1c', margin: 0 }}>{error}</p>}
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                <button type="button" onClick={() => setOpen(false)} disabled={busy}>
                  取消
                </button>
                <button type="submit" disabled={busy}>
                  {busy ? '提交中…' : '提交'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
