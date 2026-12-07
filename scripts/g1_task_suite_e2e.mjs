#!/usr/bin/env node
/**
 * G1 真实任务集：自动跑 3 个典型任务并输出 N/3 成功率与耗时。
 *
 * 运行：
 *   NODE_PATH=/tmp/vibe-e2e/node_modules node scripts/g1_task_suite_e2e.mjs
 *
 * 默认使用 mock provider（确定性、快）；真实模型：
 *   G1_PROVIDER=auto NODE_PATH=... node scripts/g1_task_suite_e2e.mjs
 *
 * 产物：
 *   reports/g1/g1_<timestamp>.json
 *   reports/g1/g1_<timestamp>.md
 */
import { createRequire } from 'node:module'
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const require = createRequire(import.meta.url)

function loadPlaywright() {
  try {
    return require('playwright-core')
  } catch {
    // ESM 不读取 NODE_PATH，显式按目录回退。
  }
  const candidates = [
    process.env.PLAYWRIGHT_CORE_DIR,
    ...(process.env.NODE_PATH || '')
      .split(path.delimiter)
      .filter(Boolean)
      .map((dir) => path.join(dir, 'playwright-core')),
  ].filter(Boolean)
  for (const candidate of candidates) {
    try {
      return require(candidate)
    } catch {
      // 继续尝试
    }
  }
  throw new Error('缺少 playwright-core；请设置 NODE_PATH 或 PLAYWRIGHT_CORE_DIR')
}

const { chromium } = loadPlaywright()
const WEB = process.env.WEB_URL || 'http://127.0.0.1:5173'
function resolveChrome() {
  if (process.env.CHROME_BIN) return process.env.CHROME_BIN
  const expected = chromium.executablePath()
  if (fs.existsSync(expected)) return expected
  const cache = path.join(os.homedir(), '.cache', 'ms-playwright')
  if (fs.existsSync(cache)) {
    const candidates = fs
      .readdirSync(cache)
      .filter((item) => item.startsWith('chromium-'))
      .sort()
      .reverse()
    for (const item of candidates) {
      const binary = path.join(cache, item, 'chrome-linux64', 'chrome')
      if (fs.existsSync(binary)) return binary
    }
  }
  return expected
}

const CHROME = resolveChrome()
const UI_ACCEPTANCE = process.env.G1_UI_ACCEPTANCE !== '0'
const UI_RUNNER_PORT = Number(process.env.UI_RUNNER_PORT || 8771)
const PLAYWRIGHT_DIRS = [
  process.env.PLAYWRIGHT_CORE_DIR,
  ...(process.env.NODE_PATH || '')
    .split(path.delimiter)
    .filter(Boolean)
    .map((dir) => path.join(dir, 'playwright-core')),
  path.join(os.homedir(), '.npm-global', 'lib', 'node_modules', 'playwright-core'),
].filter(Boolean)

function resolvePlaywrightDir() {
  return PLAYWRIGHT_DIRS.find((dir) => fs.existsSync(dir)) || ''
}

let UI_RUNNER_URL = ''
let uiRunnerChild = null

async function startUiRunner() {
  if (!UI_ACCEPTANCE) return ''
  if (process.env.UI_RUNNER_URL) {
    UI_RUNNER_URL = process.env.UI_RUNNER_URL.replace(/\/$/, '')
    return UI_RUNNER_URL
  }
  const runner = path.join(
    path.dirname(fileURLToPath(import.meta.url)),
    'ui_test_runner.mjs',
  )
  const playwrightDir = resolvePlaywrightDir()
  const child = spawn(process.execPath, [runner], {

    env: {
      ...process.env,
      UI_RUNNER_PORT: String(UI_RUNNER_PORT),
      CHROME_BIN: CHROME,
      ...(playwrightDir ? { PLAYWRIGHT_CORE_DIR: playwrightDir } : {}),
    },
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  uiRunnerChild = child
  child.stdout.on('data', () => {})
  child.stderr.on('data', (chunk) => {
    const text = String(chunk).trim()
    if (text) log('ui-runner', text.slice(0, 300))
  })
  child.on('exit', (code) => {
    if (code && code !== 0) log('ui-runner exited', code)
  })
  const base = `http://127.0.0.1:${UI_RUNNER_PORT}`
  for (let attempt = 0; attempt < 40; attempt += 1) {
    try {
      const response = await fetch(`${base}/health`)
      if (response.ok) {
        UI_RUNNER_URL = base
        return base
      }
    } catch {
      // runner 还没监听
    }
    await new Promise((resolve) => setTimeout(resolve, 250))
  }
  log('ui-runner 启动失败，UI 验收将标记为 FAILED')
  return ''
}

async function runUiFlow(previewUrl) {
  if (!UI_ACCEPTANCE) {
    return { status: 'SKIPPED', message: 'G1_UI_ACCEPTANCE=0' }
  }
  if (!UI_RUNNER_URL) {
    return { status: 'FAILED', message: 'UI runner 不可用' }
  }
  const target = String(previewUrl || '').split('?')[0]
  if (!target) return { status: 'SKIPPED', message: '缺少预览地址' }
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 120000)
  try {
    const response = await fetch(`${UI_RUNNER_URL}/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ previewUrl: target, timeoutMs: 90000 }),
      signal: controller.signal,
    })
    if (!response.ok) {
      return { status: 'FAILED', message: `UI runner HTTP ${response.status}` }
    }
    return await response.json()
  } catch (cause) {
    return { status: 'FAILED', message: String(cause?.message || cause) }
  } finally {
    clearTimeout(timer)
  }
}

const PROVIDER = process.env.G1_PROVIDER || 'mock'
const MODEL = process.env.G1_MODEL || 'auto'
const AI_BASE = (process.env.G1_AI_URL || 'http://127.0.0.1:8100').replace(
  /\/$/,
  '',
)
const RUN_TIMEOUT_MS = Number(process.env.G1_TASK_TIMEOUT_MS || 8 * 60 * 1000)
// 第二阶段契约可能因模型延迟超过 3 分钟；默认给 5 分钟，仍受单任务总超时约束。
const CONTRACT_WAIT_MS = Number(
  process.env.G1_CONTRACT_WAIT_MS || 5 * 60 * 1000,
)
const CONTRACT_WAIT_ROUNDS = Math.max(1, Math.ceil(CONTRACT_WAIT_MS / 2000))
const RUN_STAMP = new Date()
  .toISOString()
  .replace(/[:.]/g, '-')
  .replace('Z', '')
const RUN_DIR = path.join(
  process.cwd(),
  'reports',
  'g1',
  'runs',
  `${RUN_STAMP}-${PROVIDER}`,
)
const COMPAT_STAMP = new Date().toISOString().replace(/[:.]/g, '-')

function ensureDir(dir) {
  fs.mkdirSync(dir, { recursive: true })
  return dir
}

function writeJson(file, payload) {
  ensureDir(path.dirname(file))
  fs.writeFileSync(file, JSON.stringify(payload, null, 2))
}

async function fetchJson(url) {
  try {
    const response = await fetch(url)
    if (!response.ok) return null
    return await response.json()
  } catch {
    return null
  }
}

const TASKS = [
  {
    id: 'todo',
    name: '个人 ToDo 任务流',
    goal:
      '做一个个人 ToDo 任务流：任务列表、创建任务、状态切换、按状态筛选；' +
      '核心实体 Task(id, title, status, priority, dueDate, createdAt)；' +
      '数据持久化到 MySQL。',
    entities:
      'Task(id, title, status, priority, dueDate, createdAt)',
    flow:
      '创建任务 -> 修改状态 -> 按状态筛选 -> 完成/归档',
  },
  {
    id: 'blog',
    name: '个人博客',
    goal:
      '做一个个人博客：文章列表、文章详情、新建文章、标签筛选；' +
      '核心实体 Post(id, title, content, tags, createdAt)；' +
      '数据持久化到 MySQL。',
    entities: 'Post(id, title, content, tags, createdAt)',
    flow: '新建文章 -> 编辑内容 -> 发布 -> 按标签浏览',
  },
  {
    id: 'crm',
    name: 'CRM 客户查询页',
    goal:
      '做一个 CRM 客户查询页：客户列表、关键词搜索、按状态筛选、客户详情；' +
      '核心实体 Customer(id, name, company, status, owner, createdAt)；' +
      '数据持久化到 MySQL。',
    entities: 'Customer(id, name, company, status, owner, createdAt)',
    flow: '搜索客户 -> 按状态筛选 -> 打开详情 -> 更新跟进状态',
  },
  {
    id: 'inventory',
    name: '库存管理',
    goal:
      '做一个库存管理：商品列表、入库/出库、低库存预警、库存流水；' +
      '核心实体 Product(id, name, sku, stock, threshold)、' +
      'StockMovement(id, productId, type, quantity, createdAt)；' +
      '数据持久化到 MySQL。',
    entities:
      'Product(id, name, sku, stock, threshold)；' +
      'StockMovement(id, productId, type, quantity, createdAt)',
    flow: '新增商品 -> 入库 -> 出库 -> 低库存预警 -> 查看流水',
  },
  {
    id: 'expense',
    name: '报销审批',
    goal:
      '做一个报销审批：报销单列表、提交报销、审批通过/驳回、按状态筛选；' +
      '核心实体 Expense(id, title, amount, applicant, status, createdAt)、' +
      'Approval(id, expenseId, reviewer, decision, comment)；' +
      '数据持久化到 MySQL。',
    entities:
      'Expense(id, title, amount, applicant, status, createdAt)；' +
      'Approval(id, expenseId, reviewer, decision, comment)',
    flow: '提交报销 -> 审批通过/驳回 -> 状态筛选 -> 查看审批记录',
  },
  // 跨领域扩展：医疗 / 教育 / 物流，覆盖非办公协作类业务语汇。
  {
    id: 'appointment',
    name: '诊所预约管理',
    goal:
      '做一个诊所预约管理：预约列表、创建预约、按科室和状态筛选、预约详情；' +
      '核心实体 Appointment(id, patientName, doctor, department, ' +
      'scheduledAt, status, note)；数据持久化到 MySQL。',
    entities:
      'Appointment(id, patientName, doctor, department, scheduledAt, ' +
      'status, note)',
    flow: '创建预约 -> 按科室筛选 -> 确认/取消预约 -> 查看预约详情',
  },
  {
    id: 'course',
    name: '在线课程报名',
    goal:
      '做一个在线课程报名：课程列表、课程详情、学生报名、按分类筛选；' +
      '核心实体 Course(id, title, instructor, category, capacity, enrolled)、' +
      'Enrollment(id, courseId, studentName, status, createdAt)；' +
      '数据持久化到 MySQL。',
    entities:
      'Course(id, title, instructor, category, capacity, enrolled)；' +
      'Enrollment(id, courseId, studentName, status, createdAt)',
    flow: '浏览课程 -> 按分类筛选 -> 学生报名 -> 查看报名状态',
  },
  {
    id: 'ai_agent',
    name: 'AI 客服 Agent',
    goal:
      '做一个 AI 客服助手：对话界面，用户消息调用真实大模型 API，' +
      '展示回复并支持多轮对话与清空；核心实体 Conversation(id, question, ' +
      'answer, createdAt)；数据持久化到 MySQL。',
    entities: 'Conversation(id, question, answer, createdAt)',
    flow: '输入问题 -> 调用大模型 -> 展示回答 -> 清空对话',
  },
  {
    id: 'shipment',
    name: '物流运单跟踪',
    goal:
      '做一个物流运单跟踪：运单列表、创建运单、按状态筛选、运单详情与轨迹；' +
      '核心实体 Shipment(id, trackingNo, origin, destination, status, updatedAt)、' +
      'ShipmentEvent(id, shipmentId, location, eventType, occurredAt)；' +
      '数据持久化到 MySQL。',
    entities:
      'Shipment(id, trackingNo, origin, destination, status, updatedAt)；' +
      'ShipmentEvent(id, shipmentId, location, eventType, occurredAt)',
    flow: '创建运单 -> 更新在途状态 -> 按状态筛选 -> 查看轨迹详情',
  },
]

const ONLY_TASKS = String(process.env.G1_TASKS || '')
  .split(',')
  .map((item) => item.trim())
  .filter(Boolean)
const SELECTED_TASKS = (
  ONLY_TASKS.length
    ? TASKS.filter((task) => ONLY_TASKS.includes(task.id))
    : TASKS
).map((task) => ({
  requiresBackend: /MySQL|数据库|后端|API/i.test(task.goal),
  requiresDatabase: /MySQL|数据库/i.test(task.goal),
  ...task,
}))

const log = (...args) => console.log('[g1]', ...args)

async function answerClarification(panel, task) {
  const form = panel.locator('.architect-clarification')
  const appeared = await form
    .waitFor({ state: 'visible', timeout: 30000 })
    .then(() => true)
    .catch(() => false)
  if (!appeared) return false
  try {
    const groups = form.locator('fieldset.architect-question')
    const count = await groups.count()
    for (let index = 0; index < count; index += 1) {
      const group = groups.nth(index)
      const pills = group.locator('.choice-pills button')
      if ((await pills.count().catch(() => 0)) === 0) continue
      const selected = await group
        .locator('.choice-pills button.is-selected')
        .count()
        .catch(() => 0)
      if (selected === 0) {
        const pill = pills.first()
        if (await pill.isVisible().catch(() => false)) {
          await pill.click({ timeout: 5000 }).catch(() => {})
        }
      }
    }
    const areas = form.locator(
      'label.architect-question:not(.architect-comment) textarea',
    )
    const areaCount = await areas.count().catch(() => 0)
    for (let index = 0; index < areaCount; index += 1) {
      const area = areas.nth(index)
      const label = await area
        .locator('xpath=..')
        .innerText()
        .catch(() => '')
      if (label.includes('数据实体')) {
        await area.fill(task.entities).catch(() => {})
      } else if (label.includes('业务动作') || label.includes('交互')) {
        await area.fill(task.flow).catch(() => {})
      } else {
        await area.fill(task.goal).catch(() => {})
      }
    }
    const submit = form.getByRole('button', { name: '提交回答并继续' })
    if ((await submit.count().catch(() => 0)) === 0) return false
    await submit.click({ timeout: 10000 }).catch(() => {})
    return true
  } catch {
    // 表单可能已被契约 / 下一轮渲染替换，交给外层循环继续判断。
    return false
  }
}

async function driveV0(page, panel, task) {
  const deadline = Date.now() + RUN_TIMEOUT_MS
  for (let round = 0; round < 12; round += 1) {
    if (page.url().includes('/visual-canvas')) return
    const outcome = panel.locator('.architect-outcome', {
      hasText: 'v0 虚拟原型已生成',
    })
    if (await outcome.count()) {
      await page.waitForURL(/\/visual-canvas/, { timeout: 60000 })
      return
    }
    if ((await panel.locator('.architect-outcome.is-error').count()) > 0) {
      throw new Error(`V0 阶段失败: ${(await panel.innerText()).slice(-600)}`)
    }
    const form = panel.locator('.architect-clarification')
    const remaining = Math.max(5000, deadline - Date.now())
    const appeared = await form
      .waitFor({ state: 'visible', timeout: Math.min(60000, remaining) })
      .then(() => true)
      .catch(() => false)
    if (appeared) {
      log(task.id, 'answer V0 clarification', round + 1)
      await answerClarification(panel, task)
      await page.waitForTimeout(800)
      continue
    }
    if (page.url().includes('/visual-canvas')) return
  }
  throw new Error('V0 阶段超过 12 轮仍未产出虚拟画布')
}

async function reopenProject(page, projectName) {
  if (!projectName) return
  const switcher = page.locator('.project-switcher-button')
  if (!(await switcher.count().catch(() => 0))) return
  await switcher.click().catch(() => {})
  const item = page
    .locator('.project-menu-item')
    .filter({ hasText: projectName })
    .first()
  if (await item.count().catch(() => 0)) {
    await item.click().catch(() => {})
  }
}

async function ensureArchitectPanel(page, panel, projectName = '') {
  if (await panel.isVisible().catch(() => false)) return true
  try {
    // 产品未自动打开面板时不要白等；10 秒后立即走兜底重开。
    await panel.waitFor({ state: 'visible', timeout: 10000 })
    return true
  } catch {
    // 确认视觉后页面偶尔回到项目首页；先重新打开本项目，再尝试顶部入口。
    await reopenProject(page, projectName)
    const next = page
      .getByRole('button', { name: /下一步.*构建全栈方案/ })
      .first()
    if (await next.count().catch(() => 0)) {
      await next.click().catch(() => {})
    }
    try {
      await panel.waitFor({ state: 'visible', timeout: 60000 })
      return true
    } catch {
      return false
    }
  }
}

async function runTask(browser, task) {
  const context = await browser.newContext({
    viewport: { width: 1600, height: 1000 },
  })
  const page = await context.newPage()
  const errors = []
  page.on('pageerror', (error) => errors.push(String(error)))
  const startedAt = Date.now()
  const taskDir = ensureDir(path.join(RUN_DIR, task.id))
  const record = {
    id: task.id,
    name: task.name,
    provider: PROVIDER,
    model: MODEL,
    requirements: {
      requiresBackend: Boolean(task.requiresBackend),
      requiresDatabase: Boolean(task.requiresDatabase),
    },
    contractSummary: null,
    status: 'FAILED',
    durationMs: 0,
    timeline: {
      startedAt: new Date(startedAt).toISOString(),
      v0ReadyMs: 0,
      contractReadyMs: 0,
      fullstackReadyMs: 0,
      firstUsableMs: 0,
      finishedMs: 0,
    },
    v0Nodes: 0,
    liveTextLength: 0,
    liveTextSample: '',
    previewUrl: '',
    uiFlow: null,
    architectRunId: '',
    // 两阶段链路会 POST 两次：VISUAL_V0 与 BACKEND_BINDING。
    // 成本必须按全部 Run 汇总；只记录最后一次会漏掉 V0 的真实 token。
    architectRunIds: [],
    fullstackRunId: '',
    pageErrors: 0,
    error: '',
    fullstackError: '',
    cost: {
      architect: null,
      fullstack: {
        available: false,
        note: 'FullstackGraph 尚未采集 token usage',
      },
    },
    acceptance: {
      checks: {},
      autoAccepted: false,
      humanReview: 'PENDING',
    },
    rollback: { exercised: false, note: '任务集未触发回滚' },
    artifacts: {
      dir: path.relative(process.cwd(), taskDir),
      screenshot: '',
      record: '',
      liveText: '',
      previewUrl: '',
    },
  }
  page.on('request', (request) => {
    try {
      const url = request.url()
      if (url.includes('/architect/runs/stream')) {
        const body = request.postDataJSON()
        if (body?.runId) {
          const runId = String(body.runId)
          record.architectRunId = runId
          if (!record.architectRunIds.includes(runId)) {
            record.architectRunIds.push(runId)
          }
        }
      }
      if (url.includes('/runs/fullstack')) {
        const body = request.postDataJSON()
        if (body?.runId) record.fullstackRunId = String(body.runId)
      }
    } catch {
      // 非 JSON 请求忽略。
    }
  })
  try {
    log(task.id, 'open workspace')
    await page.goto(`${WEB}/workspace`, { waitUntil: 'domcontentloaded' })
    const demo = page.getByRole('button', { name: '一键体验（推荐）' })
    await demo.waitFor({ state: 'visible', timeout: 15000 }).catch(() => {})
    if (await demo.isVisible().catch(() => false)) await demo.click()
    await page.locator('.project-switcher-button').waitFor({ timeout: 60000 })

    log(task.id, 'create blank project')
    await page.locator('.tab-new').click()
    await page
      .locator('.new-project-dialog')
      .getByRole('button', { name: '从零开始' })
      .click()
    await page.locator('.workspace-tab').nth(1).waitFor({ timeout: 30000 })
    record.projectName =
      (await page
        .locator('.workspace-tab')
        .nth(1)
        .getAttribute('aria-label')
        .catch(() => '')) || ''
    const active = page.locator('.tab-window.is-active')
    await active.locator('.model-picker select').selectOption(PROVIDER)
    await active.locator('.canvas-start-button').click()

    // 多个项目 Tab 同时渲染 ArchitectPanel；必须限定在当前 Tab，
    // 否则 isVisible() 会读到后台项目的隐藏面板。
    const panel = page.locator('.tab-window.is-active .architect-panel')
    await panel.waitFor({ state: 'visible', timeout: 30000 })
    await panel.locator('[data-architect-goal]').fill(task.goal)
    await panel
      .locator('[data-architect-quality-tier] input[value="L2_STANDARD"]')
      .check({ force: true })
    await panel.locator('[data-architect-start]').click()

    log(task.id, 'select solution')
    const solutionList = panel.locator('[data-architect-solutions]')
    const solutionSkip = panel.locator('[data-architect-solution-skip]')
    await solutionList
      .or(solutionSkip)
      .first()
      .waitFor({ state: 'visible', timeout: 150000 })
    if (await solutionList.isVisible().catch(() => false)) {
      const option = panel.locator('[data-architect-solution-option]').first()
      await option.waitFor({ state: 'visible', timeout: 60000 })
      await option.click()
      await panel.locator('[data-architect-solution-confirm]').click()
    } else {
      await solutionSkip.click()
    }

    log(task.id, 'drive V0')
    await driveV0(page, panel, task)

    const nodes = page.locator('.vc-node')
    await nodes.first().waitFor({ state: 'visible', timeout: 60000 })
    record.v0Nodes = await nodes.count()
    record.timeline.v0ReadyMs = Date.now() - startedAt
    log(task.id, 'freeze', { v0Nodes: record.v0Nodes })
    await page
      .getByRole('button', { name: /确认视觉，进入业务审查/ })
      .click()
    await page.waitForURL(/\/workspace/, { timeout: 60000 })

    log(task.id, 'backend binding', {
      elapsedMs: Date.now() - startedAt,
      url: page.url(),
    })
    if (!(await ensureArchitectPanel(page, panel, record.projectName))) {
      throw new Error('架构师面板未重新打开（项目页可能回到演示项目）')
    }
    log(task.id, 'binding: panel visible', {
      elapsedMs: Date.now() - startedAt,
    })
    await page.waitForTimeout(800)
    const bindingClarification = panel.locator('.architect-clarification')
    const bindingContract = panel.locator('.contract-viewer')
    await bindingClarification
      .or(bindingContract)
      .first()
      .waitFor({ state: 'visible', timeout: CONTRACT_WAIT_MS })
    const bindingContractVisible = await bindingContract
      .isVisible()
      .catch(() => false)
    if (
      !bindingContractVisible &&
      (await bindingClarification.isVisible().catch(() => false))
    ) {
      await answerClarification(panel, task)
    }

    let contractReady = false
    for (let round = 0; round < CONTRACT_WAIT_ROUNDS; round += 1) {
      if (
        await panel
          .locator('.contract-viewer')
          .first()
          .isVisible()
          .catch(() => false)
      ) {
        contractReady = true
        break
      }
      if ((await panel.locator('.architect-outcome.is-error').count()) > 0) {
        throw new Error(`契约阶段失败: ${(await panel.innerText()).slice(-600)}`)
      }
      const form = panel.locator('.architect-clarification')
      if (await form.isVisible().catch(() => false)) {
        await answerClarification(panel, task)
        await page.waitForTimeout(1000)
        continue
      }
      await page.waitForTimeout(2000)
    }
    if (!contractReady) throw new Error('契约未在时限内就绪')
    log(task.id, 'binding: contract visible', {
      elapsedMs: Date.now() - startedAt,
    })

    await panel
      .locator('.architect-status')
      .filter({ hasText: '等待确认' })
      .waitFor({ timeout: 60000 })
    const tier = panel.locator('[data-quality-tier] input[value="L2_STANDARD"]')
    if (await tier.count()) await tier.first().check({ force: true })
    await panel.getByRole('button', { name: /确认契约，进入生成/ }).click()
    await panel
      .locator('.architect-status')
      .filter({ hasText: '已确认' })
      .waitFor({ timeout: 60000 })
    record.timeline.contractReadyMs = Date.now() - startedAt
    log(task.id, 'binding: contract confirmed', {
      elapsedMs: Date.now() - startedAt,
    })

    log(task.id, 'run CodeGen/fullstack')
    const generate = panel.locator('[data-visual-codegen-generate]')
    await generate.waitFor({ state: 'visible', timeout: 30000 })
    await generate.click()
    await panel
      .locator(
        '[data-visual-codegen-status="SUCCEEDED"], [data-visual-codegen-status="FAILED"]',
      )
      .first()
      .waitFor({ timeout: 480000 })
    const codegenStatus = await panel
      .locator('[data-visual-codegen-status]')
      .first()
      .getAttribute('data-visual-codegen-status')
    if (codegenStatus !== 'SUCCEEDED') {
      const panelText = await panel.innerText()
      record.fullstackError = panelText.slice(-900)
      throw new Error(`代码生成失败(${codegenStatus}): ${panelText.slice(-600)}`)
    }
    record.timeline.fullstackReadyMs = Date.now() - startedAt
    await panel.getByRole('button', { name: '关闭架构师面板' }).click()

    const liveFrame = active.locator('.canvas-live-frame')
    await liveFrame.waitFor({ state: 'visible', timeout: 60000 })
    const frame = page.frameLocator('.tab-window.is-active .canvas-live-frame')
    await frame.locator('body').waitFor({ state: 'visible', timeout: 60000 })
    // Vite 冷启动 / HMR 首次编译可能晚于 fullstack 终态几秒；
    // 在 60s 内轮询正文，且不能把“加载中…”当作可用内容。
    const loadingMarkers = ['加载中', '载入中', 'Loading', 'loading…']
    let text = ''
    let contentLoading = false
    let requiresLogin = false
    const liveDeadline = Date.now() + 60000
    while (Date.now() < liveDeadline) {
      text = await frame.locator('body').innerText().catch(() => '')
      contentLoading = loadingMarkers.some((marker) => text.includes(marker))
      requiresLogin = /登录后|请登录|用户名|ADMIN_PASSWORD/.test(text)
      if (text.trim().length >= 20 && !contentLoading) break
      await page.waitForTimeout(500)
    }
    record.contentLoading = contentLoading
    record.requiresLogin = requiresLogin
    record.liveTextLength = text.trim().length
    record.liveTextSample = text.trim().slice(0, 300)
    record.previewUrl = await active
      .locator('.canvas-live-frame')
      .getAttribute('src')
      .catch(() => '')
    record.timeline.firstUsableMs = Date.now() - startedAt
    if (record.liveTextLength < 20) throw new Error('live 画布正文为空')
    if (errors.length) throw new Error(`页面错误: ${errors.join(' | ')}`)

    record.status = 'PASSED'
  } catch (error) {
    record.error = String(error?.message || error).slice(0, 800)
  } finally {
    record.durationMs = Date.now() - startedAt
    record.timeline.finishedMs = record.durationMs
    record.pageErrors = errors.length
    const screenshotPath = path.join(taskDir, 'live.png')
    try {
      await page.screenshot({ path: screenshotPath, fullPage: false })
      record.artifacts.screenshot = path.relative(
        process.cwd(),
        screenshotPath,
      )
    } catch {
      // 失败任务可能没有可截图的页面。
    }
    // UI 验收：真实打开预览、填写新增表单、提交、刷新后确认数据仍在。
    // 没有预览地址（例如生成失败）时如实 SKIPPED，不伪造通过。
    record.uiFlow = await runUiFlow(record.previewUrl)
    if (record.architectRunId) {
      const runIds = record.architectRunIds.length
        ? record.architectRunIds
        : [record.architectRunId]
      const snapshots = await Promise.all(
        runIds.map((runId) =>
          fetchJson(`${AI_BASE}/api/v1/internal/architect/runs/${runId}`),
        ),
      )
      const usage = snapshots.reduce(
        (total, snapshot) => {
          const item = snapshot?.tokenUsage
          if (!item) return total
          total.inputTokens += Number(item.inputTokens) || 0
          total.outputTokens += Number(item.outputTokens) || 0
          total.cachedInputTokens += Number(item.cachedInputTokens) || 0
          total.totalTokens += Number(item.totalTokens) || 0
          total.calls += Number(item.calls) || 0
          total.cost += Number(item.cost) || 0
          total.available = true
          return total
        },
        {
          inputTokens: 0,
          outputTokens: 0,
          cachedInputTokens: 0,
          totalTokens: 0,
          calls: 0,
          cost: 0,
          currency: 'CNY',
          available: false,
          runIds,
        },
      )
      if (usage.available) {
        delete usage.available
        record.cost.architect = usage
      }
      const snapshot = snapshots[snapshots.length - 1]
      if (snapshot) {
        const contract = snapshot.contract || {}
        const ddl = String(contract.databaseDdl || '')
        record.contractSummary = {
          appShape: String(snapshot.appShape || ''),
          qualityTier: String(
            snapshot.qualityTier || contract.qualityTier || '',
          ),
          apiRoutes: (contract.apiRoutes || []).length,
          tables: (ddl.match(/CREATE TABLE/gi) || []).length,
          components: (contract.components || []).length,
          frontendRoutes: (contract.frontendRoutes || []).length,
        }
      }
    }
    const summary = record.contractSummary || {}
    record.acceptance.checks = {
      v0Rendered: record.v0Nodes >= 1,
      contractReady: record.timeline.contractReadyMs > 0,
      backendGenerated: record.requirements.requiresBackend
        ? summary.appShape === 'full_stack_system'
        : true,
      databaseGenerated: record.requirements.requiresDatabase
        ? Number(summary.tables || 0) > 0
        : true,
      fullstackSucceeded: record.timeline.fullstackReadyMs > 0,
      liveUsable: record.liveTextLength >= 20,
      // 页面外壳有文字不代表业务内容可用；“加载中…”未消失时不算自动验收。
      contentLoaded: !record.contentLoading,
      noPageErrors: errors.length === 0,
      // 真正操作页面：新增 → 提交 → 刷新后数据仍在。
      uiFlow: record.uiFlow?.status === 'PASSED',
    }
    record.acceptance.autoAccepted =
      record.status === 'PASSED' &&
      Object.values(record.acceptance.checks).every(Boolean)
    const liveTextPath = path.join(taskDir, 'live-text.txt')
    fs.writeFileSync(liveTextPath, record.liveTextSample || '')
    record.artifacts.liveText = path.relative(process.cwd(), liveTextPath)
    const previewPath = path.join(taskDir, 'preview-url.txt')
    fs.writeFileSync(previewPath, record.previewUrl || '')
    record.artifacts.previewUrl = path.relative(process.cwd(), previewPath)
    const recordPath = path.join(taskDir, 'record.json')
    record.artifacts.record = path.relative(process.cwd(), recordPath)
    writeJson(recordPath, record)
    await context.close().catch(() => {})
    log(task.id, record.status, {
      durationMs: record.durationMs,
      firstUsableMs: record.timeline.firstUsableMs,
      v0Nodes: record.v0Nodes,
      liveTextLength: record.liveTextLength,
      contentLoading: record.contentLoading || undefined,
      requiresLogin: record.requiresLogin || undefined,
      autoAccepted: record.acceptance.autoAccepted,
      error: record.error || undefined,
    })
  }
  return record
}

function percentile(values, p) {
  if (!values.length) return 0
  const sorted = [...values].sort((a, b) => a - b)
  return sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * p))]
}

function writeReport(records) {
  const outDir = ensureDir(path.join(process.cwd(), 'reports', 'g1'))
  ensureDir(RUN_DIR)
  const passed = records.filter((record) => record.status === 'PASSED')
  const durations = passed.map((record) => record.durationMs)
  const firstUsable = passed
    .map((record) => record.timeline?.firstUsableMs || 0)
    .filter((value) => value > 0)
  const autoAccepted = records.filter(
    (record) => record.acceptance?.autoAccepted,
  ).length
  const architectCosts = records
    .map((record) => Number(record.cost?.architect?.cost))
    .filter((value) => Number.isFinite(value))
  const summary = {
    generatedAt: new Date().toISOString(),
    provider: PROVIDER,
    model: MODEL,
    taskSetVersion: 'v2-5tasks',
    runDir: path.relative(process.cwd(), RUN_DIR),
    total: records.length,
    passed: passed.length,
    successRate: records.length ? passed.length / records.length : 0,
    autoAcceptRate: records.length ? autoAccepted / records.length : 0,
    humanAcceptance: 'PENDING',
    rollbackRate: 'NOT_EXERCISED',
    p50DurationMs: percentile(durations, 0.5),
    p95DurationMs: percentile(durations, 0.95),
    firstUsableP50Ms: percentile(firstUsable, 0.5),
    firstUsableP95Ms: percentile(firstUsable, 0.95),
    architectCostTotal:
      architectCosts.length > 0
        ? Number(architectCosts.reduce((sum, value) => sum + value, 0).toFixed(6))
        : null,
    architectCostAvg:
      architectCosts.length > 0
        ? Number(
            (
              architectCosts.reduce((sum, value) => sum + value, 0) /
              architectCosts.length
            ).toFixed(6),
          )
        : null,
    records,
  }
  const summaryJson = path.join(RUN_DIR, 'summary.json')
  writeJson(summaryJson, summary)
  const lines = [
    '# G1 任务集报告',
    '',
    `- 生成时间：${summary.generatedAt}`,
    `- Provider / Model：${summary.provider} / ${summary.model}`,
    `- 任务集：${summary.taskSetVersion}`,
    `- 成功率：**${summary.passed}/${summary.total}**`,
    `- 自动验收率：**${autoAccepted}/${summary.total}**（人工接受率待复核）`,
    `- 回滚率：未触发（任务集不执行回滚）`,
    `- P50 / P95 耗时：${(summary.p50DurationMs / 1000).toFixed(1)}s / ${(summary.p95DurationMs / 1000).toFixed(1)}s`,
    `- 首次可用 P50 / P95：${(summary.firstUsableP50Ms / 1000).toFixed(1)}s / ${(summary.firstUsableP95Ms / 1000).toFixed(1)}s`,
    `- Architect 成本合计 / 平均：${
      summary.architectCostTotal === null
        ? '未采集'
        : `${summary.architectCostTotal} / ${summary.architectCostAvg}`
    }`,
    `- 原始产物：\`${summary.runDir}\``,
    '',
    '| 任务 | 结果 | 形态 / 表 | 耗时 | 首次可用 | V0 节点 | live 文本 | UI 验收 | 自动验收 | 成本 | 截图 | 错误 |',
    '|---|---|---|---:|---:|---:|---:|---|---:|---|---|',
    ...records.map(
      (record) =>
        `| ${record.name} | ${record.status} | ${record.contractSummary?.appShape || '-'} / ${record.contractSummary?.tables ?? '-'} | ${(record.durationMs / 1000).toFixed(1)}s | ${((record.timeline?.firstUsableMs || 0) / 1000).toFixed(1)}s | ${record.v0Nodes} | ${record.liveTextLength} | ${record.uiFlow?.status || '-'} | ${record.acceptance?.autoAccepted ? '✅' : '❌'} | ${record.cost?.architect?.cost ?? '-'} | ${record.artifacts?.screenshot ? `\`${record.artifacts.screenshot}\`` : '-'} | ${record.error ? record.error.slice(0, 120) : '-'} |`,
    ),
    '',
    '> 人工接受率、回滚率需要人工按截图 / 预览复核；本报告不伪造这两项。',
  ]
  const summaryMd = path.join(RUN_DIR, 'summary.md')
  fs.writeFileSync(summaryMd, lines.join('\n'))
  // 兼容既有 platform_eval 的 g1_glob：额外写一份顶层报告。
  const compatJson = path.join(outDir, `g1_${COMPAT_STAMP}.json`)
  const compatMd = path.join(outDir, `g1_${COMPAT_STAMP}.md`)
  fs.writeFileSync(compatJson, JSON.stringify(summary, null, 2))
  fs.writeFileSync(compatMd, lines.join('\n'))
  return {
    jsonPath: summaryJson,
    mdPath: summaryMd,
    compatJson,
    compatMd,
    summary,
  }
}

async function main() {
  const browser = await chromium.launch({
    executablePath: CHROME,
    headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage'],
  })
  await startUiRunner()
  const records = []
  try {
    for (const task of SELECTED_TASKS) {
      records.push(await runTask(browser, task))
    }
  } finally {
    await browser.close()
    if (uiRunnerChild) {
      uiRunnerChild.kill('SIGTERM')
      uiRunnerChild = null
    }
  }
  const report = writeReport(records)
  log('report', report.mdPath)
  log('compat', report.compatMd)
  log('summary', {
    passed: report.summary.passed,
    total: report.summary.total,
    successRate: report.summary.successRate,
    autoAcceptRate: report.summary.autoAcceptRate,
    p50ms: report.summary.p50DurationMs,
    p95ms: report.summary.p95DurationMs,
    firstUsableP50ms: report.summary.firstUsableP50Ms,
    architectCostTotal: report.summary.architectCostTotal,
  })
}

main().catch((error) => {
  console.error('[g1] FAIL', error?.stack || error)
  process.exit(1)
})
