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
  costTotal: costs.length
    ? Number(costs.reduce((sum, value) => sum + value, 0).toFixed(6))
    : null,
  rounds,
  ok:
    failedRounds === 0 &&
    rounds.filter((round) => round.report).length === ROUNDS &&
    successRate >= MIN_SUCCESS_RATE,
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
      report: path.relative(ROOT, jsonPath),
    },
    null,
    2,
  ),
)
process.exit(summary.ok ? 0 : 1)
