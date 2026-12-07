/**
 * 管理中台 API 客户端。
 *
 * <p>M3.1 使用 Mock 身份：Authorization 仍携带本地 Token，
 * {@code X-User-Role} 由 AuthContext 中的 Mock 角色提供；BFF 的
 * {@code @IsAdmin} 切面据此返回 200 / 403。</p>
 */

export class AdminApiError extends Error {
  constructor(message, { status, code, requestId } = {}) {
    super(message)
    this.name = 'AdminApiError'
    this.status = status
    this.code = code
    this.requestId = requestId
  }
}

async function readJson(response) {
  try {
    return await response.json()
  } catch {
    return null
  }
}

/** 管理中台请求：GET / POST，统一错误归一化。 */
async function requestAdminJson(
  path,
  { token, role, signal, method = 'GET', body } = {},
) {
  const response = await fetch(path, {
    method,
    headers: {
      Accept: 'application/json',
      Authorization: `Bearer ${token ?? ''}`,
      'X-User-Role': role ?? '',
      ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  })

  const data = await readJson(response)
  if (!response.ok) {
    throw new AdminApiError(
      data?.message || `HTTP ${response.status} ${response.statusText || ''}`.trim(),
      {
        status: response.status,
        code: data?.code,
        requestId: data?.requestId,
      },
    )
  }
  return data
}

/**
 * GET /api/v1/admin/metrics
 */
export async function fetchAdminMetrics({ token, role, signal } = {}) {
  return requestAdminJson('/api/v1/admin/metrics', { token, role, signal })
}

/**
 * GET /api/v1/admin/fullstack/metrics
 *
 * BFF 透传 Python AI Core 的 Applier / 契约审计指标。
 */
export async function fetchAdminFullstackMetrics({ token, role, signal } = {}) {
  return requestAdminJson('/api/v1/admin/fullstack/metrics', {
    token,
    role,
    signal,
  })
}

/**
 * GET /api/v1/admin/gate-errors/stats
 *
 * 门禁错误高频统计：按错误码 / 指纹 / 负责 Agent 聚合。
 */
export async function fetchAdminGateErrorStats({
  token,
  role,
  signal,
  top = 10,
} = {}) {
  return requestAdminJson(`/api/v1/admin/gate-errors/stats?top=${top}`, {
    token,
    role,
    signal,
  })
}

/** GET /api/v1/admin/testing/metrics —— TestAgent 聚合指标。 */
export async function fetchAdminTestingMetrics({ token, role, signal } = {}) {
  return requestAdminJson('/api/v1/admin/testing/metrics', {
    token,
    role,
    signal,
  })
}

/** GET /api/v1/admin/testing/reports —— 最近测试报告。 */
export async function fetchAdminTestingReports({
  token,
  role,
  signal,
  limit = 5,
} = {}) {
  return requestAdminJson(`/api/v1/admin/testing/reports?limit=${limit}`, {
    token,
    role,
    signal,
  })
}

/** GET /api/v1/admin/flywheel/summary —— 反馈 / 数据集 / 候选摘要。 */
export async function fetchAdminFlywheelSummary({ token, role, signal } = {}) {
  return requestAdminJson('/api/v1/admin/flywheel/summary', {
    token,
    role,
    signal,
  })
}

/** GET /api/v1/admin/flywheel/candidates —— 候选列表。 */
export async function fetchAdminFlywheelCandidates({
  token,
  role,
  signal,
  status = '',
  kind = '',
  limit = 20,
} = {}) {
  const query = new URLSearchParams({ limit: String(limit) })
  if (status) query.set('status', status)
  if (kind) query.set('kind', kind)
  return requestAdminJson(
    `/api/v1/admin/flywheel/candidates?${query.toString()}`,
    { token, role, signal },
  )
}

/** GET /api/v1/admin/flywheel/candidates/{id}/ledger —— 候选审计台账。 */
export async function fetchAdminFlywheelLedger({
  token,
  role,
  signal,
  candidateId,
  limit = 20,
} = {}) {
  return requestAdminJson(
    `/api/v1/admin/flywheel/candidates/${encodeURIComponent(candidateId)}/ledger?limit=${limit}`,
    { token, role, signal },
  )
}

/**
 * POST /api/v1/admin/flywheel/candidates/{id}/{action}
 *
 * action: approve / canary / canary-metrics / promote / rollback / reject
 */
export async function runAdminFlywheelAction({
  token,
  role,
  signal,
  candidateId,
  action,
  payload = {},
} = {}) {
  return requestAdminJson(
    `/api/v1/admin/flywheel/candidates/${encodeURIComponent(candidateId)}/${action}`,
    { token, role, signal, method: 'POST', body: payload },
  )
}

/**
 * GET /api/v1/admin/otel/apps
 *
 * 生成应用运行态：Collector 按 service 与 tenant+app 聚合的 spans/errors。
 */
export async function fetchAdminOtelApps({ token, role, signal } = {}) {
  return requestAdminJson('/api/v1/admin/otel/apps', { token, role, signal })
}
