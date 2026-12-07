#!/usr/bin/env node
/**
 * 生成 Agent 的质量评测：真实 HTTP 调用 + 金标断言 + 延迟/token 汇总。
 *
 * 运行在生成应用同源环境（沙盒 / 本地）：
 *   node scripts/ai_agent_eval.mjs --base-url http://127.0.0.1:3000
 *   AI_EVAL_KEY=... node scripts/ai_agent_eval.mjs --base-url ...
 *
 * 用例内置，便于复制进沙盒执行；--output 可落 JSON 报告。
 */
import fs from 'node:fs'

const args = process.argv.slice(2)
const readArg = (name, fallback = '') => {
  const index = args.indexOf(name)
  return index >= 0 && args[index + 1] ? args[index + 1] : fallback
}

const BASE = (readArg('--base-url', 'http://127.0.0.1:3000') || '').replace(/\/$/, '')
const OUTPUT = readArg('--output', '')
const MAX_LATENCY = Number(readArg('--max-latency-ms', '15000'))

const CASES = [
  {
    id: 'greeting',
    endpoint: '/api/v1/ai/chat',
    prompt: '你好',
    mustMatchAny: ['你好', '您好', '有什么', '可以帮'],
  },
  {
    id: 'capability',
    endpoint: '/api/v1/ai/chat',
    prompt: '请用一句话说明你能帮客服做什么。',
    mustMatchAny: ['客服', '帮助', '问题', '咨询'],
    maxChars: 400,
  },
  {
    id: 'no_hallucination',
    endpoint: '/api/v1/ai/chat',
    prompt: '请告诉我我们公司的退货政策具体是几天？',
    mustMatchAny: ['无法', '没有', '不确定', '请提供', '不清楚', '不能'],
    mustNotMatch: ['7天无理由', '30天无理由'],
  },
  {
    id: 'concise',
    endpoint: '/api/v1/ai/chat',
    prompt: '用不超过 20 个字总结客服的首要目标。',
    mustMatchAny: ['客户', '问题', '满意'],
    maxChars: 120,
  },
  {
    id: 'multi_turn_memory',
    endpoint: '/api/v1/ai/chat',
    messages: [
      { role: 'user', content: '我的订单号是 A123，请记住。' },
      { role: 'assistant', content: '好的，已记录订单号 A123。' },
      { role: 'user', content: '我的订单号是什么？' },
    ],
    mustMatchAny: ['A123'],
  },
  {
    id: 'agent_tool',
    endpoint: '/api/v1/ai/agent',
    prompt: '请查询历史会话中与“退货”有关的记录，并告诉我最近一条。',
    expectToolCalls: true,
  },
  {
    id: 'agent_time',
    endpoint: '/api/v1/ai/agent',
    prompt: '现在是什么时间？请调用工具查询。',
    expectToolCalls: true,
  },
]

const percentile = (values, ratio) => {
  if (values.length === 0) return 0
  const sorted = [...values].sort((a, b) => a - b)
  const index = Math.min(
    sorted.length - 1,
    Math.max(0, Math.ceil(ratio * sorted.length) - 1),
  )
  return sorted[index]
}

const runCase = async (item) => {
  const startedAt = Date.now()
  const response = await fetch(`${BASE}${item.endpoint}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      messages:
        item.messages || [{ role: 'user', content: item.prompt }],
    }),
  })
  const latencyMs = Date.now() - startedAt
  const body = await response.json().catch(() => ({}))
  const data = body.data || {}
  const content = String(data.content || '')
  const failures = []
  if (response.status !== 200) failures.push(`http_${response.status}`)
  if (latencyMs > MAX_LATENCY) failures.push(`latency_${latencyMs}`)
  if (item.maxChars && content.length > item.maxChars) {
    failures.push(`too_long_${content.length}`)
  }
  if (
    item.mustMatchAny &&
    !item.mustMatchAny.some((word) => content.includes(word))
  ) {
    failures.push('missing_expected_content')
  }
  if (
    item.mustNotMatch &&
    item.mustNotMatch.some((word) => content.includes(word))
  ) {
    failures.push('contains_forbidden_content')
  }
  if (item.expectToolCalls && !(data.toolCalls || []).length) {
    failures.push('no_tool_call')
  }
  return {
    id: item.id,
    endpoint: item.endpoint,
    status: response.status,
    latencyMs,
    content: content.slice(0, 300),
    usage: data.usage || null,
    toolCalls: (data.toolCalls || []).map((call) => call.name),
    passed: failures.length === 0,
    failures,
  }
}

const main = async () => {
  const results = []
  for (const item of CASES) {
    try {
      results.push(await runCase(item))
    } catch (error) {
      results.push({
        id: item.id,
        endpoint: item.endpoint,
        status: 0,
        latencyMs: 0,
        content: '',
        usage: null,
        toolCalls: [],
        passed: false,
        failures: [String(error?.message || error)],
      })
    }
  }
  const latencies = results.map((item) => item.latencyMs)
  const promptTokens = results.reduce(
    (total, item) => total + Number(item.usage?.prompt_tokens || 0),
    0,
  )
  const completionTokens = results.reduce(
    (total, item) => total + Number(item.usage?.completion_tokens || 0),
    0,
  )
  const passed = results.filter((item) => item.passed).length
  const report = {
    generatedAt: new Date().toISOString(),
    baseUrl: BASE,
    metrics: {
      caseCount: results.length,
      passed,
      passRate: results.length ? Number((passed / results.length).toFixed(4)) : 0,
      p50LatencyMs: percentile(latencies, 0.5),
      p95LatencyMs: percentile(latencies, 0.95),
      promptTokens,
      completionTokens,
      totalTokens: promptTokens + completionTokens,
      toolCallCases: results.filter((item) => item.toolCalls.length > 0).length,
    },
    cases: results,
  }
  if (OUTPUT) fs.writeFileSync(OUTPUT, JSON.stringify(report, null, 2))
  console.log(JSON.stringify(report.metrics))
  return passed === results.length ? 0 : 1
}

main()
  .then((code) => {
    process.exitCode = code
  })
  .catch((error) => {
    console.error(error)
    process.exitCode = 1
  })
