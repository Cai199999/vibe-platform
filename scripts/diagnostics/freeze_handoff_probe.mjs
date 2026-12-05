#!/usr/bin/env node
/**
 * 诊断：冻结画布 → 工作台 → BACKEND_BINDING 的交接竞态。
 *
 * 只跑定位，不改产品逻辑；输出冻结前后 localStorage / sessionStorage、
 * Architect Run POST 与面板状态的时间线。默认 mock provider。
 *
 *   node scripts/diagnostics/freeze_handoff_probe.mjs
 */
import { createRequire } from 'node:module'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'

const require = createRequire(import.meta.url)

const CANDIDATES = [
  process.env.PLAYWRIGHT_CORE_DIR,
  path.join(os.homedir(), '.npm-global', 'lib', 'node_modules', 'playwright-core'),
].filter(Boolean)
let chromium = null
for (const dir of CANDIDATES) {
  try {
    chromium = require(dir).chromium
    break
  } catch {
    // try next
  }
}
if (!chromium) throw new Error('缺少 playwright-core')

function resolveChrome() {
  if (process.env.CHROME_BIN) return process.env.CHROME_BIN
  const expected = chromium.executablePath()
  if (fs.existsSync(expected)) return expected
  const cache = path.join(os.homedir(), '.cache', 'ms-playwright')
  const found = fs
    .readdirSync(cache)
    .filter((item) => item.startsWith('chromium-'))
    .sort()
    .reverse()
    .map((item) => path.join(cache, item, 'chrome-linux64', 'chrome'))
    .find((binary) => fs.existsSync(binary))
  if (found) return found
  return expected
}

const WEB = process.env.WEB_URL || 'http://127.0.0.1:5173'
const GOAL =
  '做一个个人 ToDo 任务流：任务列表、创建任务、状态切换、按状态筛选；' +
  '核心实体 Task(id, title, status, priority, dueDate, createdAt)；' +
  '数据持久化到 MySQL。'
const ENTITIES = 'Task(id, title, status, priority, dueDate, createdAt)'
const FLOW = '创建任务 -> 修改状态 -> 按状态筛选 -> 完成/归档'

const OUT = path.join(process.cwd(), 'reports', 'diagnostics')
fs.mkdirSync(OUT, { recursive: true })

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

async function answerClarification(panel) {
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
        await pills.first().click({ timeout: 5000 }).catch(() => {})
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
      if (label.includes('数据实体')) await area.fill(ENTITIES).catch(() => {})
      else if (label.includes('业务动作') || label.includes('交互'))
        await area.fill(FLOW).catch(() => {})
      else await area.fill(GOAL).catch(() => {})
    }
    const submit = form.getByRole('button', { name: '提交回答并继续' })
    if ((await submit.count().catch(() => 0)) === 0) return false
    await submit.click({ timeout: 10000 }).catch(() => {})
    return true
  } catch {
    return false
  }
}

async function dump(page, label) {
  const data = await page.evaluate(() => {
    const parse = (storage, key) => {
      try {
        return JSON.parse(storage.getItem(key) || 'null')
      } catch {
        return null
      }
    }
    const ws = parse(window.localStorage, 'vibe.workspace.v1') || {}
    const arch = parse(window.sessionStorage, 'vibe.architect.v1') || {}
    const doc = parse(window.localStorage, 'vibe.visualDocument.v1') || {}
    const packetKeys = Object.keys(window.sessionStorage).filter((key) =>
      key.startsWith('vibe.visual.review.'),
    )
    const modes = (ws.projects || []).map((project) => ({
      id: project.id,
      name: project.name,
      files: Object.keys(project.files || {}).length,
      generated: Boolean(project.generated),
      imported: Boolean(project.imported),
      serverSynced: Boolean(project.serverSynced),
      bootstrap: project.bootstrap,
    }))
    const activeId = ws.activeTabId
    const activeArch = arch[activeId] || null
    const panel = document.querySelector('.tab-window.is-active .architect-panel')
    const activeWindow = document.querySelector('.tab-window.is-active')
    return {
      url: window.location.href,
      activeTabId: activeId,
      openTabs: ws.openTabs || [],
      modes,
      packetKeys,
      packetForActive: Boolean(
        window.sessionStorage.getItem(`vibe.visual.review.${activeId}`),
      ),
      archKeys: Object.keys(arch),
      activeArch: activeArch
        ? {
            status: activeArch.status,
            runId: activeArch.runId,
            hasContract: Boolean(activeArch.contract),
            contractPhase:
              activeArch.contract?.outputPhase || activeArch.outputPhase || '',
            contractId: activeArch.contract?.contractId || '',
            lastSeq: activeArch.lastSeq,
          }
        : null,
      visualDoc: doc
        ? {
            projectId: doc.projectId,
            status: doc.status,
            docId: doc.docId,
            contentHash: doc.metadata?.contentHash || '',
          }
        : null,
      panelVisible: Boolean(panel),
      panelText: panel ? panel.innerText.replace(/\s+/g, ' ').slice(0, 260) : '',
      activeWindowText: activeWindow
        ? activeWindow.innerText.replace(/\s+/g, ' ').slice(0, 160)
        : '',
    }
  })
  return { label, at: new Date().toISOString(), ...data }
}

async function main() {
  const browser = await chromium.launch({
    executablePath: resolveChrome(),
    headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage'],
  })
  const context = await browser.newContext({ viewport: { width: 1600, height: 1000 } })
  await context.addInitScript(() => {
    window.__storageTrace = []
    const wrap = (method) => {
      const original = Storage.prototype[method]
      Storage.prototype[method] = function (key, value) {
        try {
          window.__storageTrace.push({
            t: Date.now(),
            method,
            key: String(key),
            size: value === undefined ? 0 : String(value).length,
          })
        } catch {
          // ignore
        }
        return original.call(this, key, value)
      }
    }
    wrap('setItem')
    wrap('removeItem')
  })
  const page = await context.newPage()
  const consoleLines = []
  const posts = []
  page.on('console', (message) => {
    const text = message.text()
    if (
      /architect|visual|fullstack|storage|冻结|绑定|error/i.test(text) &&
      consoleLines.length < 200
    ) {
      consoleLines.push(`${new Date().toISOString()} ${message.type()} ${text.slice(0, 300)}`)
    }
  })
  page.on('pageerror', (error) => {
    consoleLines.push(`${new Date().toISOString()} pageerror ${String(error).slice(0, 300)}`)
  })
  page.on('request', (request) => {
    try {
      const url = request.url()
      if (
        url.includes('/architect/runs/stream') ||
        url.includes('/runs/fullstack') ||
        url.includes('/project-sources/')
      ) {
        let body = null
        try {
          body = request.postDataJSON()
        } catch {
          body = null
        }
        posts.push({
          t: new Date().toISOString(),
          method: request.method(),
          url: url.replace(/^https?:\/\/[^/]+/, ''),
          runId: body?.runId || '',
          outputPhase: body?.outputPhase || '',
          visualDocument: body?.visualDocument ? 'present' : '',
        })
      }
    } catch {
      // ignore
    }
  })

  const timeline = []
  let lastUrl = ''
  const poll = setInterval(async () => {
    try {
      const url = page.url()
      if (url !== lastUrl) {
        lastUrl = url
        timeline.push({ t: new Date().toISOString(), url })
      }
    } catch {
      // page closed
    }
  }, 100)

  try {
    await page.goto(`${WEB}/workspace`, { waitUntil: 'domcontentloaded' })
    const demo = page.getByRole('button', { name: '一键体验（推荐）' })
    await demo.waitFor({ state: 'visible', timeout: 15000 }).catch(() => {})
    if (await demo.isVisible().catch(() => false)) await demo.click()
    await page.locator('.project-switcher-button').waitFor({ timeout: 60000 })

    await page.locator('.tab-new').click()
    await page
      .locator('.new-project-dialog')
      .getByRole('button', { name: '从零开始' })
      .click()
    await page.locator('.workspace-tab').nth(1).waitFor({ timeout: 30000 })
    const active = page.locator('.tab-window.is-active')
    await active.locator('.model-picker select').selectOption('mock')
    await active.locator('.canvas-start-button').click()

    const panel = page.locator('.tab-window.is-active .architect-panel')
    await panel.waitFor({ state: 'visible', timeout: 30000 })
    await panel.locator('[data-architect-goal]').fill(GOAL)
    await panel
      .locator('[data-architect-quality-tier] input[value="L2_STANDARD"]')
      .check({ force: true })
    await panel.locator('[data-architect-start]').click()

    const solutionList = panel.locator('[data-architect-solutions]')
    const solutionSkip = panel.locator('[data-architect-solution-skip]')
    await solutionList
      .or(solutionSkip)
      .first()
      .waitFor({ state: 'visible', timeout: 150000 })
    if (await solutionList.isVisible().catch(() => false)) {
      await panel.locator('[data-architect-solution-option]').first().click()
      await panel.locator('[data-architect-solution-confirm]').click()
    } else {
      await solutionSkip.click()
    }

    const deadline = Date.now() + 300000
    while (Date.now() < deadline) {
      if (page.url().includes('/visual-canvas')) break
      const form = panel.locator('.architect-clarification')
      const appeared = await form
        .waitFor({ state: 'visible', timeout: 30000 })
        .then(() => true)
        .catch(() => false)
      if (appeared) {
        await answerClarification(panel)
        await sleep(800)
      }
      if (page.url().includes('/visual-canvas')) break
    }
    if (!page.url().includes('/visual-canvas')) {
      throw new Error('未进入虚拟画布')
    }
    await page.locator('.vc-node').first().waitFor({ timeout: 60000 })
    const nodes = await page.locator('.vc-node').count()
    const before = await dump(page, 'canvas-before-freeze')

    await page
      .getByRole('button', { name: /确认视觉，进入业务审查/ })
      .click()
    await page.waitForURL(/\/workspace/, { timeout: 60000 })

    const after = []
    for (let index = 0; index < 24; index += 1) {
      after.push(await dump(page, `after+${(index * 250) / 1000}s`))
      if (index === 3 || index === 11) {
        await page.screenshot({
          path: path.join(OUT, `freeze-handoff-${index}.png`),
        })
      }
      await sleep(250)
    }
    await page.screenshot({ path: path.join(OUT, 'freeze-handoff-final.png') })

    const storageTrace = await page.evaluate(() => window.__storageTrace || [])
    const report = {
      at: new Date().toISOString(),
      nodes,
      before,
      after,
      posts,
      timeline,
      storageTrace: storageTrace.filter(
        (entry) =>
          entry.key.includes('architect') ||
          entry.key.includes('visual') ||
          entry.key.includes('workspace'),
      ),
      consoleLines,
    }
    const file = path.join(
      OUT,
      `freeze-handoff-${new Date().toISOString().replace(/[:.]/g, '-')}.json`,
    )
    fs.writeFileSync(file, JSON.stringify(report, null, 2))
    console.log(JSON.stringify(report, null, 2))
    console.log(`[probe] report=${file}`)
  } finally {
    clearInterval(poll)
    await browser.close()
  }
}

main().catch((error) => {
  console.error('[probe] failed', error)
  process.exitCode = 1
})
