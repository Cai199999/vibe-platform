import { useState } from 'react'

export default function UploadPanel({ endpoint, params = [], label = '上传文件' }) {
  const [values, setValues] = useState({})
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')

  if (!endpoint) return null

  const updateParam = (name, value) => {
    setValues((previous) => ({ ...previous, [name]: value }))
  }

  const submit = async (event) => {
    event.preventDefault()
    if (busy) return
    const form = event.currentTarget
    if (!file) {
      setMessage('请选择文件')
      return
    }
    let url = endpoint
    for (const name of params) {
      const value = String(values[name] || '').trim()
      if (!value) {
        setMessage(`请填写 ${name}`)
        return
      }
      url = url
        .replace(`{${name}}`, encodeURIComponent(value))
        .replace(`:${name}`, encodeURIComponent(value))
    }
    const payload = new FormData()
    payload.append('file', file)
    setBusy(true)
    setMessage('')
    try {
      const response = await fetch(url, { method: 'POST', body: payload })
      if (!response.ok) throw new Error(`HTTP ${response.status}`)
      window.dispatchEvent(
        new CustomEvent('vibe-action-success', { detail: { endpoint: url } }),
      )
      setMessage('上传成功')
      setFile(null)
      form.reset()
    } catch (cause) {
      setMessage(`上传失败：${cause}`)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form
      data-upload-panel
      data-endpoint={endpoint}
      onSubmit={submit}
      style={{
        display: 'grid',
        gap: 8,
        margin: '12px 0',
        padding: 12,
        border: '1px dashed #94a3b8',
        borderRadius: 8,
      }}
    >
      <strong style={{ fontSize: 13 }}>{label}</strong>
      {params.map((name) => (
        <input
          key={name}
          value={values[name] || ''}
          onChange={(event) => updateParam(name, event.target.value)}
          placeholder={name}
          style={{ padding: '6px 8px', border: '1px solid #cbd5e1', borderRadius: 6 }}
        />
      ))}
      <input
        type="file"
        onChange={(event) => setFile(event.target.files?.[0] || null)}
        style={{ fontSize: 13 }}
      />
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <button type="submit" disabled={busy}>
          {busy ? '上传中…' : '上传'}
        </button>
        {message && <span style={{ fontSize: 12, color: '#475569' }}>{message}</span>}
      </div>
    </form>
  )
}
