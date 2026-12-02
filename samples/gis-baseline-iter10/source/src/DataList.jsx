import { useEffect, useState } from 'react'

export default function DataList({ endpoint }) {
  const [items, setItems] = useState([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(Boolean(endpoint))
  const [retryToken, setRetryToken] = useState(0)

  useEffect(() => {
    let cancelled = false
    let retryTimer = null
    if (!endpoint) {
      setLoading(false)
      return () => { cancelled = true }
    }
    const load = async (attempt) => {
      setLoading(true)
      try {
        const response = await fetch(endpoint)
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        const data = await response.json()
        if (cancelled) return
        const rows = Array.isArray(data)
          ? data
          : data.items || data.data || data.records || data.results || []
        setItems(Array.isArray(rows) ? rows : [])
        setError('')
        setLoading(false)
      } catch (cause) {
        if (cancelled) return
        if (attempt < 2) {
          // 后端瞬断 / HMR 重启：1s、2s 两次自动退避重试。
          retryTimer = setTimeout(() => load(attempt + 1), 1000 * (attempt + 1))
          return
        }
        setError(String(cause))
        setLoading(false)
      }
    }
    load(0)
    return () => {
      cancelled = true
      if (retryTimer) clearTimeout(retryTimer)
    }
  }, [endpoint, retryToken])

  // 表单提交成功后自动 refetch，保证新数据立刻出现在列表里。
  useEffect(() => {
    const refresh = () => setRetryToken((value) => value + 1)
    window.addEventListener('vibe-action-success', refresh)
    return () => window.removeEventListener('vibe-action-success', refresh)
  }, [])

  const tableStyle = { width: '100%', borderCollapse: 'collapse', fontSize: 13 }
  const cellStyle = { border: '1px solid #cbd5e1', padding: '6px 8px', textAlign: 'left' }
  if (!endpoint) return <p style={{ color: '#64748b' }}>未配置数据端点</p>
  if (loading) return <p style={{ color: '#64748b' }}>加载中…</p>
  if (error) {
    return (
      <div style={{ display: 'grid', gap: 8 }}>
        <p style={{ color: '#b91c1c' }}>加载失败：{error}</p>
        <button
          type="button"
          onClick={() => {
            setError('')
            setRetryToken((value) => value + 1)
          }}
        >
          重试
        </button>
      </div>
    )
  }
  if (!items.length) return <p style={{ color: '#64748b' }}>暂无数据</p>
  const columns = Object.keys(items[0]).slice(0, 8)
  return (
    <div data-testid="data-list" style={{ overflowX: 'auto' }}>
      <table style={tableStyle}>
        <thead>
          <tr>
            {columns.map((key) => (
              <th key={key} style={cellStyle}>{key}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((row, index) => (
            <tr key={row.id ?? index}>
              {columns.map((key) => (
                <td key={key} style={cellStyle}>
                  {typeof row[key] === 'object' ? JSON.stringify(row[key]) : String(row[key] ?? '')}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
