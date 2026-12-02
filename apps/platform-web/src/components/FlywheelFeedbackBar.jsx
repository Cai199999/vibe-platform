import { useState } from 'react'
import { submitFlywheelFeedback } from '../workspace/flywheelClient.js'

/**
 * 生成结果反馈：有用 / 有问题，可补一句说明。
 *
 * 只采集用户判断，不自动晋级候选；反馈进入飞轮后由数据集与闸门决定用途。
 */
export default function FlywheelFeedbackBar({
  token,
  projectId = '',
  runId = '',
  caseId = '',
  label = '这次生成结果可用吗？',
}) {
  const [outcome, setOutcome] = useState('')
  const [comment, setComment] = useState('')
  const [status, setStatus] = useState('idle')
  const [error, setError] = useState('')

  if (!runId) return null
  if (status === 'sent') {
    return (
      <div data-flywheel-feedback data-state="sent" style={wrapStyle}>
        <span style={{ fontSize: 13, color: '#475569' }}>
          已记录反馈，谢谢。
        </span>
      </div>
    )
  }

  const submit = async () => {
    if (!outcome || status === 'sending') return
    setStatus('sending')
    setError('')
    try {
      await submitFlywheelFeedback({
        token,
        projectId,
        runId,
        caseId,
        outcome,
        category: 'quality',
        comment,
      })
      setStatus('sent')
    } catch (cause) {
      setStatus('error')
      setError(cause?.message || '提交失败')
    }
  }

  return (
    <div data-flywheel-feedback data-state={status} style={wrapStyle}>
      <span style={{ fontSize: 13, color: '#475569' }}>{label}</span>
      {!outcome && (
        <div style={{ display: 'flex', gap: 8 }}>
          <button
            className="ghost-button"
            type="button"
            onClick={() => setOutcome('accepted')}
          >
            👍 有用
          </button>
          <button
            className="ghost-button"
            type="button"
            onClick={() => setOutcome('rejected')}
          >
            👎 有问题
          </button>
        </div>
      )}
      {outcome && (
        <div style={{ display: 'grid', gap: 8, width: '100%' }}>
          <textarea
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            placeholder={
              outcome === 'rejected'
                ? '哪里不对？例如页面缺失、数据没保存、样式错位'
                : '可选：哪一点最有用'
            }
            rows={2}
            maxLength={2000}
            style={textareaStyle}
          />
          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <button
              className="primary-button"
              type="button"
              disabled={status === 'sending'}
              onClick={submit}
            >
              {status === 'sending' ? '提交中…' : '提交反馈'}
            </button>
            <button
              className="ghost-button"
              type="button"
              disabled={status === 'sending'}
              onClick={() => {
                setOutcome('')
                setError('')
              }}
            >
              取消
            </button>
            {error && (
              <span style={{ fontSize: 12, color: '#b91c1c' }}>{error}</span>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

const wrapStyle = {
  display: 'flex',
  flexWrap: 'wrap',
  alignItems: 'center',
  gap: 10,
  padding: '10px 12px',
  marginTop: 12,
  border: '1px solid #e2e8f0',
  borderRadius: 8,
  background: '#f8fafc',
}

const textareaStyle = {
  width: '100%',
  padding: '8px 10px',
  border: '1px solid #cbd5e1',
  borderRadius: 6,
  fontSize: 13,
  fontFamily: 'inherit',
  resize: 'vertical',
}
