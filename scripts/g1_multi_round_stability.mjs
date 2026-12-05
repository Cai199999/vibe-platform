#!/usr/bin/env node
/**
 * 多轮任务稳定性评测：连续 N 轮跑同一批 G1 真实任务。
 *
 * 默认 3 轮 × 5 任务，汇总成功率与 P50/P95；成功率 < 0.9 时以非 0 退出，
 * 供飞轮门禁（successRate）使用。
 *
 * 运行：
 *   G1_PROVIDER=auto NODE_PATH=$(npm root -g) \
 *     node scripts/g1_multi_round_stability.mjs
 *
 * 产物：
 *   reports/g1/stability_<timestamp>.json
 *   reports/g1/stability_<timestamp>.md
 */
import { execSync, spawnSync } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'

const ROOT = process.cwd()
const ROUNDS = Math.max(1, Number(process.env.G1_ROUNDS || 3))
const MIN_SUCCESS_RATE = Number(process.env.G1_MIN_SUCCESS_RATE || 0.9)
const SUITE = path.join(ROOT, 'scripts', 'g1_task_suite_e2e.mjs')
const REPORT_DIR = path.join(ROOT, 'reports', 'g1')

function resolveNodePath() {
  if (process.env.NODE_PATH) return process.env.NODE_PATH
  try {
    return execSync('npm root -g', { encoding: 'utf8' }).trim()
  } catch {
    return ''
  }
}

function g1Reports() {
  if (!fs.existsSync(REPORT_DIR)) return new Set()
  return new Set(
    fs
      .readdirSync(REPORT_DIR)
      .filter((name) => /^g1_.+\.json$/.test(name))
      .map((name) => path.join(REPORT_DIR, name)),
  )
}

function percentile(values, p) {
  if (!values.length) return 0
  const sorted = [...values].sort((a, b) => a - b)
  return sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * p))]
}

function previousStabilityReport() {
  if (!fs.existsSync(REPORT_DIR)) return null
  const files = fs
    .readdirSync(REPORT_DIR)
    .filter((name) => /^stability_.+\.json$/.test(name))
    .map((name) => path.join(REPORT_DIR, name))
    .sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs)
  if (!files.length) return null
  try {
    return { path: files[0], data: JSON.parse(fs.readFileSync(files[0], 'utf8')) }
  } catch {
    return null
  }
}

const REGRESSION_RULES = [
  { metric: 'successRate', title: '任务成功率下降', goal: 'G1', direction: 'higher', tolerance: 0.02, mode: 'absolute' },
  { metric: 'p50DurationMs', title: 'P50 耗时上升', goal: 'G1', direction: 'lower', tolerance: 0.15, mode: 'relative' },
  { metric: 'p95DurationMs', title: 'P95 耗时上升', goal: 'G1', direction: 'lower', tolerance: 0.15, mode: 'relative' },
  { metric: 'costTotal', title: '评测成本上升', goal: 'G3', direction: 'lower', tolerance: 0.15, mode: 'relative' },
]

function compareWithPrevious(current) {
  const previous = previousStabilityReport()
  if (!previous) {
    return { status: 'NO_BASELINE', blocked: false, baseline: '', metrics: [], regressions: [], signals: [] }
  }
  const baseline = previous.data
  const metrics = []
  const regressions = []
  for (const rule of REGRESSION_RULES) {
    const base = Number(baseline[rule.metric])
    const now = Number(current[rule.metric])
    if (!Number.isFinite(base) || !Number.isFinite(now)) continue
    const allowed =
      rule.direction === 'higher'
        ? base - (rule.mode === 'relative' ? Math.abs(base) * rule.tolerance : rule.tolerance)
        : base + (rule.mode === 'relative' ? Math.abs(base) * rule.tolerance : rule.tolerance)
    const regressed = rule.direction === 'higher' ? now < allowed : now > allowed
    const item = {
      metric: rule.metric,
      title: rule.title,
      goal: rule.goal,
      baseline: base,
      current: now,
      delta: now - base,
      tolerance: rule.tolerance,
      regressed,
    }
    metrics.push(item)
    if (regressed) regressions.push(item)
  }
  const grouped = new Map()
  for (const item of regressions) {
    if (!grouped.has(item.goal)) grouped.set(item.goal, [])
    grouped.get(item.goal).push(item)
  }
  const signals = [...grouped.entries()].map(([goalId, items]) => ({
    goalId,
    title: `修复评测回归：${items.map((item) => item.title).join('、')}`,
    score: 70,
    target: 90,
    gaps: items.map(
      (item) => `${item.title}：${item.baseline} → ${item.current}（容差 ${item.tolerance}）`,
    ),
    evidence: '自动回归对比：退化项阻塞发布',
  }))
  return {
    status: regressions.length ? 'REGRESSED' : 'OK',
    blocked: regressions.length > 0,
    baseline: path.relative(ROOT, previous.path),
    metrics,
    regressions,
    signals,
  }
}

function writeJson(file, data) {
  fs.writeFileSync(file, JSON.stringify(data, null, 2))
}

const nodePath = resolveNodePath()
const env = { ...process.env }
if (nodePath) env.NODE_PATH = nodePath

const startedAt = new Date()
const rounds = []
const allRecords = []
let failedRounds = 0

for (let round = 1; round <= ROUNDS; round += 1) {
  const before = g1Reports()
  console.log(`[stability] round ${round}/${ROUNDS} start`)
  const result = spawnSync(process.execPath, [SUITE], {
    cwd: ROOT,
    env,
    stdio: 'inherit',
  })
  const after = [...g1Reports()].filter((file) => !before.has(file))
  after.sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs)
  if (result.status !== 0 || after.length === 0) {
    failedRounds += 1
    rounds.push({
      round,
      ok: false,
      exitCode: result.status,
      error: `suite exit=${result.status}, new report=${after.length}`,
    })
    continue
  }
  const report = JSON.parse(fs.readFileSync(after[0], 'utf8'))
  allRecords.push(...(report.records || []))
  const roundOk = report.passed === report.total
  if (!roundOk) failedRounds += 1
  rounds.push({
    round,
    ok: roundOk,
    report: path.relative(ROOT, after[0]),
    total: report.total,
    passed: report.passed,
    successRate: report.successRate,
    p50DurationMs: report.p50DurationMs,
    p95DurationMs: report.p95DurationMs,
    costTotal: report.architectCostTotal,
  })
  console.log(
    `[stability] round ${round} ${report.passed}/${report.total} ` +
      `P50=${(report.p50DurationMs / 1000).toFixed(1)}s ` +
      `P95=${(report.p95DurationMs / 1000).toFixed(1)}s`,
  )
}

const passedRecords = allRecords.filter((record) => record.status === 'PASSED')
const durations = passedRecords
  .map((record) => Number(record.durationMs))
  .filter((value) => Number.isFinite(value))
const total = allRecords.length
const successRate = total ? passedRecords.length / total : 0
const costs = rounds
  .map((round) => Number(round.costTotal))
  .filter((value) => Number.isFinite(value))
const costTotal = costs.length
  ? Number(costs.reduce((sum, value) => sum + value, 0).toFixed(6))
  : null
const regression = compareWithPrevious({
  successRate: Number(successRate.toFixed(4)),
  p50DurationMs: percentile(durations, 0.5),
  p95DurationMs: percentile(durations, 0.95),
  costTotal,
})
const summary = {
  generatedAt: new Date().toISOString(),
  startedAt: startedAt.toISOString(),
  provider: process.env.G1_PROVIDER || 'auto',
  roundsRequested: ROUNDS,
  roundsCompleted: rounds.filter((round) => round.report).length,
  failedRounds,
  total,
  passed: passedRecords.length,
  successRate: Number(successRate.toFixed(4)),
  minSuccessRate: MIN_SUCCESS_RATE,
  p50DurationMs: percentile(durations, 0.5),
  p95DurationMs: percentile(durations, 0.95),
  costTotal,
  regression,
  rounds,
  ok:
    failedRounds === 0 &&
    rounds.filter((round) => round.report).length === ROUNDS &&
    successRate >= MIN_SUCCESS_RATE &&
    !regression.blocked,
}

const stamp = summary.generatedAt.replace(/[:.]/g, '-')
const jsonPath = path.join(REPORT_DIR, `stability_${stamp}.json`)
const mdPath = path.join(REPORT_DIR, `stability_${stamp}.md`)
fs.mkdirSync(REPORT_DIR, { recursive: true })
writeJson(jsonPath, summary)
fs.writeFileSync(
  mdPath,
  [
    '# G1 多轮稳定性评测',
    '',
    `- 轮次：${summary.roundsCompleted}/${summary.roundsRequested}`,
    `- 成功率：**${summary.passed}/${summary.total} = ${(summary.successRate * 100).toFixed(1)}%**（门槛 ${(MIN_SUCCESS_RATE * 100).toFixed(0)}%）`,
    `- P50 / P95 耗时：${(summary.p50DurationMs / 1000).toFixed(1)}s / ${(summary.p95DurationMs / 1000).toFixed(1)}s`,
    `- 成本合计：${summary.costTotal ?? '未采集'}`,
    `- 回归对比：**${summary.regression.status}**（基线 ${summary.regression.baseline || '-'}）`,
    '',
    '| 轮次 | 通过 | P50 | P95 | 成本 | 报告 |',
    '|---|---:|---:|---:|---:|---|',
    ...rounds.map(
      (round) =>
        `| ${round.round} | ${
          round.report ? `${round.passed}/${round.total}` : round.error
        } | ${
          round.p50DurationMs != null
            ? `${(round.p50DurationMs / 1000).toFixed(1)}s`
            : '-'
        } | ${
          round.p95DurationMs != null
            ? `${(round.p95DurationMs / 1000).toFixed(1)}s`
            : '-'
        } | ${round.costTotal ?? '-'} | ${round.report ? `\`${round.report}\`` : '-'} |`,
    ),
    '',
  ].join('\n'),
)
console.log(
  JSON.stringify(
    {
      ok: summary.ok,
      successRate: summary.successRate,
      passed: summary.passed,
      total: summary.total,
      roundsCompleted: summary.roundsCompleted,
      p50ms: summary.p50DurationMs,
      p95ms: summary.p95DurationMs,
      regression: summary.regression.status,
      report: path.relative(ROOT, jsonPath),
    },
    null,
    2,
  ),
)
process.exit(summary.ok ? 0 : 1)
