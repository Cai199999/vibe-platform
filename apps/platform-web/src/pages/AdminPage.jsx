import { useCallback, useEffect, useRef, useState } from 'react'
import AdminHeader from '../components/AdminHeader.jsx'
import { useAuth } from '../auth/AuthContext.jsx'
import {
  fetchAdminFlywheelCandidates,
  fetchAdminFlywheelLedger,
  fetchAdminFlywheelSummary,
  fetchAdminFullstackMetrics,
  fetchAdminGateErrorStats,
  fetchAdminMetrics,
  fetchAdminOtelApps,
  fetchAdminTestingMetrics,
  fetchAdminTestingReports,
  runAdminFlywheelAction,
} from '../admin/adminClient.js'

const REFRESH_MS = 30_000

const NUMBER = new Intl.NumberFormat('zh-CN')
const TIME = new Intl.DateTimeFormat('zh-CN', {
  hour12: false,
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
})

/**
 * Agent 颜色按“实体”固定分配，不随排名变化。
 * 取值来自 dataviz 参考色板中针对深色背景校验通过的前四个分类槽位。
 */
const AGENT_COLORS = {
  ui_graph: '#3987e5',
  architect_graph: '#d95926',
  backend_coder: '#199e70',
  script_agent: '#c98500',
}
const FALLBACK_COLORS = ['#3987e5', '#d95926', '#199e70', '#c98500', '#d55181', '#9085e9']

const STATUS_META = {
  SUCCEEDED: { label: '成功', tone: 'success' },
  FAILED: { label: '失败', tone: 'failed' },
  RUNNING: { label: '运行中', tone: 'running' },
  AWAITING_APPROVAL: { label: '待审批', tone: 'warn' },
  AWAITING_CLARIFICATION: { label: '待澄清', tone: 'warn' },
  AWAITING_CONTRACT: { label: '待确认', tone: 'warn' },
  CANCELLED: { label: '已取消', tone: 'muted' },
  REJECTED: { label: '已拒绝', tone: 'muted' },
}

function colorForAgent(agentId = '') {
  if (AGENT_COLORS[agentId]) return AGENT_COLORS[agentId]
  let hash = 0
  for (let index = 0; index < agentId.length; index += 1) {
    hash = (hash * 31 + agentId.charCodeAt(index)) >>> 0
  }
  return FALLBACK_COLORS[hash % FALLBACK_COLORS.length]
}

function formatPercent(rate, digits = 1) {
  const value = Number(rate)
  if (!Number.isFinite(value)) return '—'
  return `${(value * 100).toFixed(digits)}%`
}

function formatDuration(milliseconds) {
  const value = Math.max(0, Number(milliseconds) || 0)
  if (value < 1000) return `${Math.round(value)} ms`
  const seconds = value / 1000
  if (seconds < 60) return `${seconds.toFixed(1)} s`
  const minutes = Math.floor(seconds / 60)
  const rest = Math.round(seconds % 60)
  return `${minutes}m ${String(rest).padStart(2, '0')}s`
}

function formatTokens(value) {
  return NUMBER.format(Math.max(0, Number(value) || 0))
}

function formatCost(value, currency = 'CNY') {
  const amount = Number(value) || 0
  return `${currency} ${amount.toFixed(4)}`
}

function formatTime(iso) {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  return TIME.format(date)
}

function freshnessLabel(seconds) {
  if (seconds == null) return '等待数据'
  if (seconds < 5) return '刚刚更新'
  if (seconds < 60) return `${seconds} 秒前更新`
  return `${Math.floor(seconds / 60)} 分钟前更新`
}

function KpiIcon({ name }) {
  const paths = {
    sandbox: (
      <>
        <path d="M12 3 4 7.2v9.6L12 21l8-4.2V7.2L12 3Z" />
        <path d="m4 7.2 8 4.2 8-4.2M12 11.4V21" />
      </>
    ),
    runs: (
      <>
        <circle cx="12" cy="12" r="8.5" />
        <path d="m10 8.5 5 3.5-5 3.5v-7Z" />
      </>
    ),
    success: (
      <>
        <circle cx="12" cy="12" r="8.5" />
        <path d="m8 12.2 2.6 2.6L16 9.6" />
      </>
    ),
    duration: (
      <>
        <circle cx="12" cy="12" r="8.5" />
        <path d="M12 7.5V12l3 1.8" />
      </>
    ),
  }
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      {paths[name]}
    </svg>
  )
}

function KpiCard({ icon, label, value, hint }) {
  return (
    <article className="admin-kpi">
      <div className="admin-kpi-top">
        <span className="admin-kpi-label">{label}</span>
        <span className="admin-kpi-icon">
          <KpiIcon name={icon} />
        </span>
      </div>
      <strong className="admin-kpi-value">{value}</strong>
      <span className="admin-kpi-hint">{hint}</span>
    </article>
  )
}

function AgentShareChart({ items }) {
  if (!items?.length) {
    return (
      <div className="admin-empty">
        <strong>暂无 Agent 调用数据</strong>
        <span>执行一次画布修改或全栈设计后，这里会显示调用占比。</span>
      </div>
    )
  }

  return (
    <div className="admin-agent-chart" role="list" aria-label="各 Agent 调用次数占比">
      {items.map((item) => {
        const color = colorForAgent(item.agentId)
        const percent = Math.max(0, Math.min(100, Number(item.percentage) * 100))
        return (
          <div className="admin-agent-row" role="listitem" key={item.agentId}>
            <div className="admin-agent-legend">
              <span className="admin-agent-swatch" style={{ background: color }} aria-hidden="true" />
              <span className="admin-agent-names">
                <strong>{item.displayName}</strong>
                <code>{item.agentId}</code>
              </span>
            </div>
            <div
              className="admin-agent-track"
              tabIndex={0}
              aria-label={`${item.displayName} 占比 ${formatPercent(item.percentage)}，共 ${item.runs} 次`}
            >
              <div
                className="admin-agent-bar"
                style={{
                  width: `${Math.max(percent, 1.5)}%`,
                  background: color,
                }}
              />
              <span className="admin-agent-tooltip" role="tooltip">
                {NUMBER.format(item.runs)} 次 · {formatPercent(item.percentage)}
              </span>
            </div>
            <div className="admin-agent-stat">
              <strong>{formatPercent(item.percentage)}</strong>
              <span>{NUMBER.format(item.runs)} 次</span>
            </div>
          </div>
        )
      })}
    </div>
  )
}

function AgentUsageTable({ items }) {
  if (!items?.length) {
    return (
      <div className="admin-empty">
        <strong>暂无 Token 消耗数据</strong>
        <span>执行一次 Architect、全栈生成或画布修改后，这里会按 Agent 拆分。</span>
      </div>
    )
  }
  const maxTokens = Math.max(...items.map((item) => Number(item.totalTokens) || 0), 1)

  return (
    <div className="admin-table-wrap">
      <table className="admin-table">
        <thead>
          <tr>
            <th scope="col">Agent / 节点</th>
            <th scope="col">范围</th>
            <th scope="col" className="is-numeric">输入</th>
            <th scope="col" className="is-numeric">输出</th>
            <th scope="col" className="is-numeric">合计</th>
            <th scope="col" className="is-numeric">成本</th>
            <th scope="col">消耗占比</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => {
            const percent = Math.max(
              1.5,
              ((Number(item.totalTokens) || 0) / maxTokens) * 100,
            )
            return (
              <tr key={`${item.scope}:${item.agentId}`}>
                <td>
                  <div className="admin-table-agent">
                    <strong>{item.displayName || item.agentId}</strong>
                    <code>{item.agentId}</code>
                  </div>
                </td>
                <td>
                  <span className="admin-badge">
                    {item.scope === 'node' ? '节点级' : 'Run 级'}
                  </span>
                </td>
                <td className="is-numeric">{formatTokens(item.inputTokens)}</td>
                <td className="is-numeric">{formatTokens(item.outputTokens)}</td>
                <td className="is-numeric">{formatTokens(item.totalTokens)}</td>
                <td className="is-numeric">
                  {formatCost(item.cost, item.currency || 'CNY')}
                </td>
                <td>
                  <div className="admin-agent-track">
                    <div
                      className="admin-agent-bar"
                      style={{
                        width: `${percent}%`,
                        background: colorForAgent(item.agentId),
                      }}
                    />
                  </div>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function RecentRunsTable({ runs }) {
  if (!runs?.length) {
    return (
      <div className="admin-empty">
        <strong>暂无执行记录</strong>
        <span>发起一次 Run 后，这里会展示 RunID、Agent、状态与耗时。</span>
      </div>
    )
  }

  return (
    <div className="admin-table-wrap">
      <table className="admin-table">
        <thead>
          <tr>
            <th scope="col">Run ID</th>
            <th scope="col">Agent</th>
            <th scope="col">状态</th>
            <th scope="col" className="is-numeric">
              耗时
            </th>
            <th scope="col">开始时间</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => {
            const meta = STATUS_META[run.status] ?? { label: run.status, tone: 'muted' }
            return (
              <tr key={run.runId}>
                <td>
                  <code className="admin-run-id" title={run.runId}>
                    {run.runId}
                  </code>
                </td>
                <td>
                  <span className="admin-table-agent">
                    <i
                      className="admin-agent-swatch"
                      style={{ background: colorForAgent(run.agentId) }}
                      aria-hidden="true"
                    />
                    <span>
                      <strong>{run.agentName}</strong>
                      <code>{run.agentId}</code>
                    </span>
                  </span>
                </td>
                <td>
                  <span className={`admin-status is-${meta.tone}`}>
                    <i aria-hidden="true" />
                    {meta.label}
                  </span>
                </td>
                <td className="is-numeric">
                  <span className="admin-duration">{formatDuration(run.durationMs)}</span>
                </td>
                <td>
                  <span className="admin-time">{formatTime(run.startedAt)}</span>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function healthTone(rate, { warn = 0.05, danger = 0.2 } = {}) {
  const value = Number(rate)
  if (!Number.isFinite(value)) return 'neutral'
  if (value >= danger) return 'danger'
  if (value >= warn) return 'warn'
  return 'success'
}

function HealthBar({ label, ratio, hint, tone }) {
  const rate = Number(ratio?.rate)
  const safeRate = Number.isFinite(rate) ? Math.max(0, Math.min(1, rate)) : 0
  const hasSample = Number(ratio?.denominator) > 0
  return (
    <div className={`admin-health-metric is-${tone}`}>
      <div className="admin-health-metric-head">
        <span>{label}</span>
        <strong>{hasSample ? formatPercent(safeRate) : '—'}</strong>
      </div>
      <div
        className="admin-health-track"
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(safeRate * 100)}
      >
        <div
          className="admin-health-bar"
          style={{ width: hasSample ? `${Math.max(safeRate * 100, 1.5)}%` : '0%' }}
        />
      </div>
      <span className="admin-health-hint">
        {hint ?? (
          hasSample
            ? `${NUMBER.format(ratio.numerator)} / ${NUMBER.format(ratio.denominator)} 次`
            : '暂无门禁样本'
        )}
      </span>
    </div>
  )
}

/**
 * “系统健康与缺陷拦截”卡片。
 *
 * 指标来自 Python AI Core 进程内聚合，由 BFF 透传。健康接口失败必须
 * 独立降级，不能影响上方主看板数据。
 */
function SystemHealthCard({ health }) {
  const data = health?.data
  const applierRate = data?.applierBlockRate
  const misretry = Number(data?.contractMisretryCount ?? 0)
  const misretryTone = misretry <= 0 ? 'success' : misretry <= 2 ? 'warn' : 'danger'
  const hasBlockSample = Number(applierRate?.denominator) > 0
  const blockTone = hasBlockSample ? healthTone(applierRate?.rate) : 'neutral'
  // 多表 AST 通过率越高越好，与“拦截率越低越好”的方向相反。
  const passRate = Number(data?.multiTableAstPassRate?.rate)
  const hasPassSample = Number(data?.multiTableAstPassRate?.denominator) > 0
  const multiTableTone = !hasPassSample
    ? 'neutral'
    : passRate >= 0.95
      ? 'success'
      : passRate >= 0.8
        ? 'warn'
        : 'danger'

  return (
    <section className="admin-panel admin-health-panel" aria-labelledby="system-health-title">
      <div className="admin-panel-head">
        <div>
          <h2 id="system-health-title">系统健康与缺陷拦截</h2>
          <p>Applier AST 门禁与契约缺陷归因的实时聚合，指标来自 Python AI Core。</p>
        </div>
        <span
          className={`admin-health-status ${
            health?.status === 'ready'
              ? 'is-online'
              : health?.status === 'error'
                ? 'is-offline'
                : 'is-loading'
          }`}
        >
          <i aria-hidden="true" />
          {health?.status === 'ready'
            ? 'AI Core 指标在线'
            : health?.status === 'error'
              ? 'AI Core 指标不可用'
              : '读取中'}
        </span>
      </div>

      {health?.status === 'error' && (
        <div className="admin-health-empty" role="status">
          <strong>监控闭环暂不可用</strong>
          <span>{health.error?.message || 'BFF 未能从 AI Core 读取指标。'}</span>
          <code>{health.error?.code || 'AI_CORE_METRICS_UNAVAILABLE'}</code>
        </div>
      )}

      {health?.status !== 'error' && (
        <div className="admin-health-grid">
          <HealthBar
            label="Applier 拦截率"
            ratio={applierRate}
            tone={blockTone}
            hint={
              applierRate?.denominator > 0
                ? `${NUMBER.format(applierRate.numerator)} 次拦截 / ${NUMBER.format(
                    applierRate.denominator,
                  )} 次 AST 门禁`
                : '暂无门禁样本'
            }
          />

          <div className={`admin-health-count is-${misretryTone}`}>
            <span>契约缺陷误重试</span>
            <strong>{NUMBER.format(misretry)}</strong>
            <span className="admin-health-hint">
              {misretry === 0 ? '未发生本可避免的重试' : '目标为 0 次，需检查契约审计'}
            </span>
          </div>

          <HealthBar
            label="多表 AST 通过率"
            ratio={data?.multiTableAstPassRate}
            tone={multiTableTone}
            hint={
              data?.multiTableAstPassRate?.denominator > 0
                ? `${NUMBER.format(
                    data.multiTableAstPassRate.numerator,
                  )} 次通过 / ${NUMBER.format(
                    data.multiTableAstPassRate.denominator,
                  )} 次检查`
                : '暂无多表契约样本'
            }
          />

          <div className="admin-health-split">
            <div>
              <span>JOIN 拦截</span>
              <strong>{NUMBER.format(data?.details?.applierBlockedByJoin ?? 0)}</strong>
            </div>
            <div>
              <span>其他 ORM 拦截</span>
              <strong>{NUMBER.format(data?.details?.applierBlockedOther ?? 0)}</strong>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}

function DashboardSkeleton() {
  return (
    <>
      <section className="admin-kpis" aria-hidden="true">
        {[0, 1, 2, 3].map((item) => (
          <div className="admin-kpi is-skeleton" key={item}>
            <span className="admin-skeleton-line is-short" />
            <span className="admin-skeleton-line is-value" />
            <span className="admin-skeleton-line" />
          </div>
        ))}
      </section>
      <section className="admin-panel is-skeleton" aria-hidden="true">
        <span className="admin-skeleton-line is-short" />
        <span className="admin-skeleton-line is-block" />
      </section>
      <section className="admin-panel is-skeleton" aria-hidden="true">
        <span className="admin-skeleton-line is-short" />
        <span className="admin-skeleton-line is-block" />
      </section>
    </>
  )
}

/**
 * M3.1 管理中台看板。
 *
 * 访问控制由 /admin 路由守卫与 BFF @IsAdmin 双层保证；本页只负责
 * 拉取 /api/v1/admin/metrics 并渲染。
 */
function GateErrorPanel({ state }) {
  const data = state?.data
  if (state?.status === 'error') {
    return (
      <section className="admin-panel" data-admin-gate-errors>
        <div className="admin-panel-head">
          <div>
            <h2>门禁错误 Top</h2>
            <p>确定性门禁错误按指纹聚合，统计修复次数与负责 Agent。</p>
          </div>
        </div>
        <p className="admin-panel-empty">
          门禁错误统计暂不可用：{state.error?.message || 'AI Core 未返回数据'}
        </p>
      </section>
    )
  }
  const topErrors = Array.isArray(data?.topErrors) ? data.topErrors : []
  return (
    <section className="admin-panel" data-admin-gate-errors>
      <div className="admin-panel-head">
        <div>
          <h2>门禁错误 Top</h2>
          <p>
            确定性错误按指纹聚合；单错误最多修复 {data?.maxAttempts ?? 3} 次，
            超过后回到 Architect。
          </p>
        </div>
        <span className="admin-panel-meta">
          {NUMBER.format(data?.total ?? 0)} 条 · 耗尽{' '}
          {NUMBER.format(data?.exhausted ?? 0)}
        </span>
      </div>
      {topErrors.length > 0 ? (
        <ul className="admin-gate-list">
          {topErrors.map((item) => (
            <li key={item.fingerprint}>
              <div className="admin-gate-main">
                <code>{item.code}</code>
                <span>{item.message}</span>
              </div>
              <div className="admin-gate-meta">
                <strong>{NUMBER.format(item.count ?? 0)}×</strong>
                <span>{item.lastStage || item.lastAgent || '—'}</span>
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="admin-panel-empty">
          暂无门禁错误记录；新 Run 触发门禁拦截或失败后会出现在这里。
        </p>
      )}
    </section>
  )
}

function TestingPanel({ state }) {
  const metrics = state?.metrics
  const reports = state?.reports || []
  if (!metrics && state?.status === 'error') {
    return (
      <section className="admin-panel" data-admin-testing>
        <div className="admin-panel-head">
          <div>
            <h2>测试验收</h2>
            <p>TestAgent 分级验收：L1 预览 / L2 业务闭环 / L3 生产仿真。</p>
          </div>
        </div>
        <p className="admin-panel-empty">
          测试指标暂不可用：{state.error?.message || 'AI Core 未返回数据'}
        </p>
      </section>
    )
  }
  const checks = metrics?.checks || {}
  const tiers = Object.entries(metrics?.byTier || {})
  return (
    <section className="admin-panel" data-admin-testing>
      <div className="admin-panel-head">
        <div>
          <h2>测试验收</h2>
          <p>
            L1/L2 自动验收仅供交付参考；L3 需要生产仿真沙盒，未接入时如实跳过。
          </p>
        </div>
        <span className="admin-panel-meta">
          {NUMBER.format(metrics?.totalRuns ?? 0)} 次测试
        </span>
      </div>
      <div className="admin-testing-stats">
        <article>
          <span>检查通过率</span>
          <strong>{formatPercent(metrics?.checkPassRate)}</strong>
          <em>
            {NUMBER.format(checks.passed ?? 0)} / {NUMBER.format(checks.total ?? 0)}
          </em>
        </article>
        <article>
          <span>失败 / 异常</span>
          <strong>
            {NUMBER.format((checks.failed ?? 0) + (checks.error ?? 0))}
          </strong>
          <em>跳过 {NUMBER.format(checks.skipped ?? 0)}</em>
        </article>
        <article>
          <span>平均检查耗时</span>
          <strong>{formatDuration(metrics?.averageCheckDurationMs)}</strong>
          <em>{metrics?.lastRunAt ? formatTime(metrics.lastRunAt) : '暂无运行'}</em>
        </article>
      </div>
      {tiers.length > 0 && (
        <div className="admin-testing-tiers">
          {tiers.map(([tier, values]) => (
            <span key={tier}>
              {tier} · {NUMBER.format(values.runs ?? 0)} 次 · 通过{' '}
              {NUMBER.format(values.passed ?? 0)}
            </span>
          ))}
        </div>
      )}
      {reports.length > 0 ? (
        <ul className="admin-gate-list">
          {reports.map((report) => (
            <li key={report.reportId}>
              <div className="admin-gate-main">
                <code>{report.tier}</code>
                <span>
                  {report.status} · {report.advisory || report.sourceRunId}
                </span>
              </div>
              <div className="admin-gate-meta">
                <strong>
                  {NUMBER.format(report.summary?.passed ?? 0)}/
                  {NUMBER.format(report.summary?.total ?? 0)}
                </strong>
                <span>{report.summary?.skipped ? '含跳过' : '自动'}</span>
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="admin-panel-empty">
          暂无测试报告；通过 /api/v1/internal/testing/runs 触发一次验收。
        </p>
      )}
    </section>
  )
}

const FLYWHEEL_STATUS_LABEL = {
  DRAFT: '草稿',
  EVALUATED: '待审批',
  APPROVED: '已审批',
  CANARY: '灰度中',
  PROMOTED: '已全量',
  REJECTED: '已拒绝',
  ROLLED_BACK: '已回滚',
}

function FlywheelPanel({ state, session, user, onRefresh }) {
  const [busy, setBusy] = useState(null)
  const [actionError, setActionError] = useState(null)
  const [ledger, setLedger] = useState({
    candidateId: '',
    loading: false,
    items: [],
    error: null,
  })

  const summary = state?.summary
  const candidates = state?.candidates || []
  const actor = user?.name || 'admin'

  const runAction = useCallback(
    async (candidate, action, payload = {}) => {
      setBusy({ candidateId: candidate.id, action })
      setActionError(null)
      try {
        await runAdminFlywheelAction({
          token: session?.token,
          role: user?.role,
          candidateId: candidate.id,
          action,
          payload,
        })
        onRefresh?.()
      } catch (cause) {
        setActionError({
          candidateId: candidate.id,
          message: cause?.message || '操作失败',
          code: cause?.code,
        })
      } finally {
        setBusy(null)
      }
    },
    [onRefresh, session?.token, user?.role],
  )

  const toggleLedger = useCallback(
    async (candidate) => {
      if (ledger.candidateId === candidate.id) {
        setLedger({ candidateId: '', loading: false, items: [], error: null })
        return
      }
      setLedger({ candidateId: candidate.id, loading: true, items: [], error: null })
      try {
        const response = await fetchAdminFlywheelLedger({
          token: session?.token,
          role: user?.role,
          candidateId: candidate.id,
          limit: 20,
        })
        setLedger({
          candidateId: candidate.id,
          loading: false,
          items: response?.data?.items || [],
          error: null,
        })
      } catch (cause) {
        setLedger({
          candidateId: candidate.id,
          loading: false,
          items: [],
          error: cause,
        })
      }
    },
    [ledger.candidateId, session?.token, user?.role],
  )

  if (!summary && state?.status === 'error') {
    return (
      <section className="admin-panel" data-admin-flywheel>
        <div className="admin-panel-head">
          <div>
            <h2>评测飞轮</h2>
            <p>反馈采集、数据集版本与候选审批 / 灰度 / 回滚。</p>
          </div>
        </div>
        <p className="admin-panel-empty">
          飞轮数据暂不可用：{state.error?.message || 'AI Core 未返回数据'}
        </p>
      </section>
    )
  }

  const statusCounts = summary?.candidates?.byStatus || {}
  const actionDisabled = (candidate) =>
    busy?.candidateId === candidate.id && busy?.action

  return (
    <section className="admin-panel" data-admin-flywheel>
      <div className="admin-panel-head">
        <div>
          <h2>评测飞轮</h2>
          <p>
            候选先评测、再人工审批，灰度指标越界自动回滚；本面板只做治理动作，
            不注册候选。
          </p>
        </div>
        <span className="admin-panel-meta">
          {NUMBER.format(summary?.candidates?.total ?? 0)} 个候选
        </span>
      </div>

      <div className="admin-testing-stats">
        <article>
          <span>用户反馈</span>
          <strong>{NUMBER.format(summary?.feedback?.total ?? 0)}</strong>
          <em>已脱敏入湖</em>
        </article>
        <article>
          <span>数据集版本</span>
          <strong>{NUMBER.format(summary?.datasets?.total ?? 0)}</strong>
          <em>{summary?.datasets?.latest || '暂无版本'}</em>
        </article>
        <article>
          <span>待审批 / 灰度中</span>
          <strong>
            {NUMBER.format(statusCounts.EVALUATED ?? 0)} /{' '}
            {NUMBER.format(statusCounts.CANARY ?? 0)}
          </strong>
          <em>未训练模型</em>
        </article>
      </div>

      {actionError && (
        <p className="admin-inline-error" role="alert">
          <strong>{actionError.code || '操作失败'}</strong>
          <span>{actionError.message}</span>
        </p>
      )}

      {candidates.length > 0 ? (
        <div className="admin-table-wrap">
          <table className="admin-table">
            <thead>
              <tr>
                <th>候选</th>
                <th>状态</th>
                <th>闸门</th>
                <th>质量 / 成本 / P95</th>
                <th>动作</th>
              </tr>
            </thead>
            <tbody>
              {candidates.map((candidate) => {
                const metrics = candidate.candidateMetrics || {}
                const gate = candidate.gate || {}
                const disabled = Boolean(actionDisabled(candidate))
                return (
                  <tr key={candidate.id}>
                    <td>
                      <code>{candidate.kind}</code>
                      <div className="admin-gate-meta">
                        <strong>{candidate.version}</strong>
                        <span>{candidate.createdBy || 'system'}</span>
                      </div>
                    </td>
                    <td>
                      <span className="admin-badge">
                        {FLYWHEEL_STATUS_LABEL[candidate.status] || candidate.status}
                      </span>
                    </td>
                    <td>
                      {gate.passed ? (
                        <span>通过</span>
                      ) : (
                        <span>未通过{gate.failed?.length ? `：${gate.failed.join('/')}` : ''}</span>
                      )}
                    </td>
                    <td>
                      {metrics.quality === undefined
                        ? '—'
                        : `${formatPercent(metrics.quality)} · ${formatCost(
                            metrics.cost,
                            'CNY',
                          )} · ${Number(metrics.p95 ?? 0).toFixed(1)}s`}
                    </td>
                    <td>
                      <div className="admin-page-actions">
                        {candidate.status === 'EVALUATED' && (
                          <button
                            className="primary-button"
                            type="button"
                            disabled={disabled || !gate.passed}
                            onClick={() =>
                              runAction(candidate, 'approve', {
                                approvedBy: actor,
                                note: '管理台审批',
                              })
                            }
                          >
                            审批
                          </button>
                        )}
                        {candidate.status === 'APPROVED' && (
                          <button
                            className="primary-button"
                            type="button"
                            disabled={disabled}
                            onClick={() =>
                              runAction(candidate, 'canary', { percent: 10, actor })
                            }
                          >
                            灰度 10%
                          </button>
                        )}
                        {candidate.status === 'CANARY' && (
                          <>
                            <button
                              className="ghost-button"
                              type="button"
                              disabled={
                                disabled ||
                                !candidate.candidateMetrics ||
                                Object.keys(candidate.candidateMetrics).length === 0
                              }
                              onClick={() =>
                                runAction(candidate, 'canary-metrics', {
                                  metrics: candidate.candidateMetrics || {},
                                  actor,
                                })
                              }
                            >
                              回填指标
                            </button>
                            <button
                              className="primary-button"
                              type="button"
                              disabled={disabled || !gate.passed}
                              onClick={() => runAction(candidate, 'promote', { actor })}
                            >
                              全量
                            </button>
                          </>
                        )}
                        {(candidate.status === 'CANARY' ||
                          candidate.status === 'PROMOTED') && (
                          <button
                            className="ghost-button is-danger"
                            type="button"
                            disabled={disabled}
                            onClick={() =>
                              runAction(candidate, 'rollback', {
                                actor,
                                reason: '管理台人工回滚',
                              })
                            }
                          >
                            回滚
                          </button>
                        )}
                        {(candidate.status === 'DRAFT' ||
                          candidate.status === 'EVALUATED' ||
                          candidate.status === 'APPROVED') && (
                          <button
                            className="ghost-button"
                            type="button"
                            disabled={disabled}
                            onClick={() =>
                              runAction(candidate, 'reject', {
                                actor,
                                reason: '管理台拒绝',
                              })
                            }
                          >
                            拒绝
                          </button>
                        )}
                        <button
                          className="ghost-button"
                          type="button"
                          onClick={() => toggleLedger(candidate)}
                        >
                          {ledger.candidateId === candidate.id ? '收起台账' : '台账'}
                        </button>
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="admin-panel-empty">
          暂无候选；通过 `/api/v1/internal/flywheel/candidates` 注册并评测后出现。
        </p>
      )}

      {ledger.candidateId && (
        <div className="admin-gate-list-wrap">
          {ledger.loading && <p className="admin-panel-empty">台账加载中…</p>}
          {ledger.error && (
            <p className="admin-panel-empty">
              台账加载失败：{ledger.error.message}
            </p>
          )}
          {!ledger.loading && !ledger.error && (
            <ul className="admin-gate-list">
              {ledger.items.map((event) => (
                <li key={event.id}>
                  <div className="admin-gate-main">
                    <code>{event.type}</code>
                    <span>
                      {event.fromStatus || '—'} → {event.toStatus || '—'}
                    </span>
                  </div>
                  <div className="admin-gate-meta">
                    <strong>{event.actor}</strong>
                    <span>{formatTime(event.at)}</span>
                  </div>
                </li>
              ))}
              {ledger.items.length === 0 && (
                <li>
                  <div className="admin-gate-main">
                    <span>暂无台账记录</span>
                  </div>
                </li>
              )}
            </ul>
          )}
        </div>
      )}
    </section>
  )
}

function OtelAppPanel({ state }) {
  const apps = Object.entries(state.apps || {})
  const services = Object.entries(state.services || {})
  return (
    <section className="admin-panel admin-table-panel" data-admin-otel>
      <div className="admin-panel-head">
        <div>
          <h2>生成应用运行态</h2>
          <p>
            来自 OTel Collector 的 span 聚合：按租户 + 应用统计错误率与延迟，
            覆盖 AI / Agent / 工具调用。
          </p>
        </div>
        <span className="admin-panel-meta">
          {NUMBER.format(apps.length)} 个应用 · {NUMBER.format(services.length)} 个服务
        </span>
      </div>

      {state.error && (
        <p className="admin-inline-error" role="alert">
          <strong>Collector 暂不可用</strong>
          <span>{String(state.error.message || state.error)}</span>
        </p>
      )}

      {apps.length === 0 ? (
        <p className="admin-panel-empty">还没有生成应用上报 span。</p>
      ) : (
        <div className="admin-table-wrap">
          <table className="admin-table">
            <thead>
              <tr>
                <th>应用 / 租户</th>
                <th>Spans</th>
                <th>错误率</th>
                <th>平均 / 最大</th>
                <th>最近 Trace</th>
              </tr>
            </thead>
            <tbody>
              {apps.map(([key, app]) => (
                <tr key={key}>
                  <td>
                    <strong>{app.appName || app.appId || key}</strong>
                    <div className="admin-gate-meta">
                      <code>{app.appId || key}</code>
                      <span>tenant: {app.tenantId || 'unknown'}</span>
                    </div>
                  </td>
                  <td>{NUMBER.format(app.spans ?? 0)}</td>
                  <td>
                    {formatPercent(app.errorRate ?? 0)}
                    <div className="admin-gate-meta">
                      <span>{NUMBER.format(app.errors ?? 0)} 个错误</span>
                    </div>
                  </td>
                  <td>
                    {Math.round(app.avgDurationMs ?? 0)}ms /{' '}
                    {Math.round(app.maxDurationMs ?? 0)}ms
                  </td>
                  <td>
                    <code>{app.lastTraceId || '—'}</code>
                    <div className="admin-gate-meta">
                      <span>{app.lastSpanName || ''}</span>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

export default function AdminPage() {
  const { session, user } = useAuth()
  const abortRef = useRef(null)
  const [state, setState] = useState({
    status: 'loading',
    data: null,
    error: null,
    refreshing: false,
    fetchedAt: null,
  })
  const [health, setHealth] = useState({
    status: 'loading',
    data: null,
    error: null,
  })
  const [gateErrors, setGateErrors] = useState({
    status: 'loading',
    data: null,
    error: null,
  })
  const [testing, setTesting] = useState({
    status: 'loading',
    metrics: null,
    reports: [],
    error: null,
  })
  const [flywheel, setFlywheel] = useState({
    status: 'loading',
    summary: null,
    candidates: [],
    error: null,
  })
  const [otelApps, setOtelApps] = useState({
    status: 'loading',
    apps: {},
    services: {},
    error: null,
  })

  const load = useCallback(
    async ({ silent = false } = {}) => {
      abortRef.current?.abort()
      const controller = new AbortController()
      abortRef.current = controller

      setState((previous) => {
        if (silent && previous.data) {
          return { ...previous, refreshing: true, error: null }
        }
        return { status: 'loading', data: null, error: null, refreshing: false, fetchedAt: null }
      })

      try {
        // 健康指标、全栈指标与门禁统计并行拉取；附属接口失败不得阻断主看板。
        const [
          metricsResult,
          healthResult,
          gateResult,
          testingMetricsResult,
          testingReportsResult,
          flywheelSummaryResult,
          flywheelCandidatesResult,
          otelAppsResult,
        ] = await Promise.allSettled([
          fetchAdminMetrics({
            token: session?.token,
            role: user?.role,
            signal: controller.signal,
          }),
          fetchAdminFullstackMetrics({
            token: session?.token,
            role: user?.role,
            signal: controller.signal,
          }),
          fetchAdminGateErrorStats({
            token: session?.token,
            role: user?.role,
            signal: controller.signal,
            top: 10,
          }),
          fetchAdminTestingMetrics({
            token: session?.token,
            role: user?.role,
            signal: controller.signal,
          }),
          fetchAdminTestingReports({
            token: session?.token,
            role: user?.role,
            signal: controller.signal,
            limit: 5,
          }),
          fetchAdminFlywheelSummary({
            token: session?.token,
            role: user?.role,
            signal: controller.signal,
          }),
          fetchAdminFlywheelCandidates({
            token: session?.token,
            role: user?.role,
            signal: controller.signal,
            limit: 20,
          }),
          fetchAdminOtelApps({
            token: session?.token,
            role: user?.role,
            signal: controller.signal,
          }),
        ])
        if (controller.signal.aborted) return

        if (healthResult.status === 'fulfilled') {
          setHealth({
            status: 'ready',
            data: healthResult.value?.data ?? null,
            error: null,
          })
        } else {
          setHealth({
            status: 'error',
            data: null,
            error: healthResult.reason,
          })
        }

        if (gateResult.status === 'fulfilled') {
          setGateErrors({
            status: 'ready',
            data: gateResult.value?.data ?? null,
            error: null,
          })
        } else {
          setGateErrors({
            status: 'error',
            data: null,
            error: gateResult.reason,
          })
        }

        if (
          testingMetricsResult.status === 'fulfilled' ||
          testingReportsResult.status === 'fulfilled'
        ) {
          setTesting({
            status: 'ready',
            metrics:
              testingMetricsResult.status === 'fulfilled'
                ? testingMetricsResult.value?.data ?? null
                : null,
            reports:
              testingReportsResult.status === 'fulfilled'
                ? testingReportsResult.value?.data?.reports ?? []
                : [],
            error:
              testingMetricsResult.status === 'rejected'
                ? testingMetricsResult.reason
                : null,
          })
        } else {
          setTesting({
            status: 'error',
            metrics: null,
            reports: [],
            error: testingMetricsResult.reason,
          })
        }

        if (
          flywheelSummaryResult.status === 'fulfilled' ||
          flywheelCandidatesResult.status === 'fulfilled'
        ) {
          setFlywheel({
            status: 'ready',
            summary:
              flywheelSummaryResult.status === 'fulfilled'
                ? flywheelSummaryResult.value?.data ?? null
                : null,
            candidates:
              flywheelCandidatesResult.status === 'fulfilled'
                ? flywheelCandidatesResult.value?.data?.items ?? []
                : [],
            error:
              flywheelSummaryResult.status === 'rejected'
                ? flywheelSummaryResult.reason
                : null,
          })
        } else {
          setFlywheel({
            status: 'error',
            summary: null,
            candidates: [],
            error: flywheelSummaryResult.reason,
          })
        }

        if (otelAppsResult.status === 'fulfilled') {
          setOtelApps({
            status: 'ready',
            apps: otelAppsResult.value?.apps ?? {},
            services: otelAppsResult.value?.services ?? {},
            error: otelAppsResult.value?.error ?? null,
          })
        } else {
          setOtelApps({
            status: 'error',
            apps: {},
            services: {},
            error: otelAppsResult.reason,
          })
        }

        if (metricsResult.status === 'rejected') {
          throw metricsResult.reason
        }
        setState({
          status: 'ready',
          data: metricsResult.value?.data ?? null,
          error: null,
          refreshing: false,
          fetchedAt: Date.now(),
        })
      } catch (cause) {
        if (cause?.name === 'AbortError' || controller.signal.aborted) return
        setState((previous) => ({
          status: previous.data ? 'ready' : 'error',
          data: previous.data,
          error: cause,
          refreshing: false,
          fetchedAt: previous.fetchedAt,
        }))
      }
    },
    [session?.token, user?.role],
  )

  useEffect(() => {
    load()
    const timer = window.setInterval(() => load({ silent: true }), REFRESH_MS)
    return () => {
      window.clearInterval(timer)
      abortRef.current?.abort()
    }
  }, [load])

  const { data, error, status, refreshing, fetchedAt } = state
  const overview = data?.overview
  const agentRuns = data?.agentDistribution?.reduce((sum, item) => sum + item.runs, 0) ?? 0

  return (
    <div className="app-shell admin-shell">
      <AdminHeader />

      <main className="admin-main" aria-labelledby="admin-title">
        <div className="admin-page-head">
          <div>
            <span className="eyebrow">Admin Console</span>
            <h1 id="admin-title">系统概览</h1>
            <p>多 Agent 调度、沙盒与 Run 执行质量的实时聚合视图。</p>
          </div>
          <div className="admin-page-actions">
            {data?.demo && <span className="admin-badge is-demo">演示数据</span>}
            {data?.timezone && <span className="admin-badge">{data.timezone}</span>}
            <span className="admin-freshness" title={fetchedAt ? new Date(fetchedAt).toLocaleString('zh-CN') : undefined}>
              {data ? freshnessLabel(data.freshnessSeconds) : '加载中'}
            </span>
            <button
              className="ghost-button admin-refresh"
              type="button"
              onClick={() => load({ silent: Boolean(data) })}
              disabled={refreshing || status === 'loading'}
            >
              <span className={refreshing ? 'admin-refresh-glyph is-spinning' : 'admin-refresh-glyph'} aria-hidden="true">
                ↻
              </span>
              {refreshing ? '刷新中' : '刷新'}
            </button>
          </div>
        </div>

        {error && (
          <div className="admin-inline-error" role="alert">
            <strong>{error.status === 403 ? '管理员权限已失效' : '最近一次刷新失败'}</strong>
            <span>{error.message}</span>
            {error.requestId && <code>requestId: {error.requestId}</code>}
          </div>
        )}

        {status === 'loading' && <DashboardSkeleton />}

        {status === 'error' && (
          <section className="admin-panel admin-error-panel" role="alert">
            <span className="admin-error-code">{error?.code || error?.status || 'METRICS_ERROR'}</span>
            <h2>{error?.status === 403 ? '没有管理中台权限' : '指标加载失败'}</h2>
            <p>{error?.message || 'BFF 未返回可用的指标数据。'}</p>
            {error?.requestId && (
              <p className="admin-error-meta">
                requestId: <code>{error.requestId}</code>
              </p>
            )}
            <button className="primary-button" type="button" onClick={() => load()}>
              重新加载
            </button>
          </section>
        )}

        {status === 'ready' && data && (
          <>
            <section className="admin-kpis" aria-label="核心指标">
              <KpiCard
                icon="sandbox"
                label="活跃沙盒"
                value={NUMBER.format(overview?.activeSandboxes ?? 0)}
                hint="当前存活预览容器"
              />
              <KpiCard
                icon="runs"
                label="今日 Run"
                value={NUMBER.format(overview?.totalRunsToday ?? 0)}
                hint={`累计记录 ${NUMBER.format(overview?.totalRuns ?? 0)} 次`}
              />
              <KpiCard
                icon="success"
                label="成功率"
                value={formatPercent(overview?.successRate)}
                hint={
                  overview?.successRateSampleSize
                    ? `样本 ${NUMBER.format(overview.successRateSampleSize)} 次终态 Run`
                    : '暂无成功/失败样本'
                }
              />
              <KpiCard
                icon="duration"
                label="平均耗时"
                value={formatDuration(overview?.averageDurationMs)}
                hint="成功与失败 Run 墙钟均值"
              />
              <KpiCard
                icon="runs"
                label="累计 Token"
                value={formatTokens(data.usage?.totalTokens)}
                hint={`输入 ${formatTokens(
                  data.usage?.inputTokens,
                )} / 输出 ${formatTokens(data.usage?.outputTokens)}`}
              />
              <KpiCard
                icon="success"
                label="累计成本"
                value={formatCost(
                  data.usage?.cost,
                  data.usage?.currency || 'CNY',
                )}
                hint={
                  data.usage?.runsWithUsage
                    ? `${NUMBER.format(
                        data.usage.runsWithUsage,
                      )} 个 Run · 均值 ${formatCost(
                        data.usage.averageCost,
                        data.usage.currency || 'CNY',
                      )}`
                    : '暂无带 usage 的 Run'
                }
              />
            </section>

            <SystemHealthCard health={health} />

            <GateErrorPanel state={gateErrors} />
            <TestingPanel state={testing} />
            <FlywheelPanel
              state={flywheel}
              session={session}
              user={user}
              onRefresh={() => load({ silent: true })}
            />
            <OtelAppPanel state={otelApps} />

            <section className="admin-panel admin-chart-panel" aria-labelledby="agent-distribution-title">
              <div className="admin-panel-head">
                <div>
                  <h2 id="agent-distribution-title">Agent 调用分布</h2>
                  <p>按已记录 Run 的次数占比，颜色与 Agent 固定绑定。</p>
                </div>
                <span className="admin-panel-meta">{NUMBER.format(agentRuns)} 次调用</span>
              </div>
              <AgentShareChart items={data.agentDistribution} />
            </section>

            <section className="admin-panel admin-table-panel" aria-labelledby="agent-usage-title">
              <div className="admin-panel-head">
                <div>
                  <h2 id="agent-usage-title">Agent Token 消耗</h2>
                  <p>
                    Run 级含归档回灌；节点级来自本次进程收到的 Architect /
                    全栈节点事件。
                  </p>
                </div>
                <span className="admin-panel-meta">
                  {NUMBER.format(data.agentUsage?.length || 0)} 个 Agent / 节点
                </span>
              </div>
              <AgentUsageTable items={data.agentUsage} />
            </section>

            <section className="admin-panel admin-table-panel" aria-labelledby="recent-runs-title">
              <div className="admin-panel-head">
                <div>
                  <h2 id="recent-runs-title">最近执行</h2>
                  <p>最近 10 次 Run，包含正在进行中的任务。</p>
                </div>
                <span className="admin-panel-meta">自动刷新 30s</span>
              </div>
              <RecentRunsTable runs={data.recentRuns} />
            </section>

            <footer className="admin-footnote">
              <span>
                Run 级指标已从归档回灌，服务重启不清零；节点级 Token
                仅统计本次进程。
              </span>
              {data.generatedAt && <span>生成于 {formatTime(data.generatedAt)}</span>}
            </footer>
          </>
        )}
      </main>
    </div>
  )
}
