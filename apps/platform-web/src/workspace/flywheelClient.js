/**
 * 评测飞轮：用户反馈入口。
 *
 * 反馈文本由服务端脱敏后按租户落盘，前端只负责采集“结果是否可用”。
 */

export async function submitFlywheelFeedback({
  token,
  projectId = '',
  runId = '',
  caseId = '',
  outcome = '',
  rating,
  category = 'quality',
  comment = '',
  metadata = {},
} = {}) {
  const payload = {
    projectId,
    runId,
    caseId,
    outcome,
    category,
    comment,
    metadata,
  }
  if (rating !== undefined && rating !== null) payload.rating = rating

  const response = await fetch('/api/v1/flywheel/feedback', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      Authorization: `Bearer ${token ?? ''}`,
    },
    body: JSON.stringify(payload),
  })
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    throw new Error(body?.message || `HTTP ${response.status}`)
  }
  return body
}
