#!/usr/bin/env node
/**
 * 浏览器级 E2E：视觉 CodeGen 的 CODE 失败澄清 → 同一 Run 断点恢复。
 *
 * 链路：新建空项目 → Architect V0 澄清/契约 → 虚拟画布冻结 →
 * BACKEND_BINDING 澄清/确认 → Visual CodeGen 首次失败 → 澄清弹窗 →
 * 提交 → 同一 Run 恢复并 SUCCEEDED。
 *
 * 前置：
 *   docker compose up -d
 *   FULLSTACK_DIAGNOSTIC_FAIL_NODE=BackendCoder \
 *     docker compose up -d python-ai
 *   NODE_PATH=$(npm root -g) node scripts/fullstack_clarification_ui_e2e.mjs
 */
import { createRequire } from 'node:module'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')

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
  throw new Error('缺少 playwright-core；请设置 NODE_PATH')
}

const { chromium } = loadPlaywright()
const WEB = process.env.WEB_URL || 'http://127.0.0.1:5173'
const BFF = process.env.BFF_URL || 'http://127.0.0.1:8080'

function resolveChrome() {
  if (process.env.CHROME_BIN) return process.env.CHROME_BIN
  const expected = chromium.executablePath()
  if (fs.existsSync(expected)) return expected
  // playwright-core 的版本可能比已下载的浏览器旧/新；按目录回退。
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
const SCREENSHOT_DIR = path.join(ROOT, 'docs', 'screenshots')
const GOAL =
  '做一个订单管理后台：成员登录后查看订单列表，并能在表单里新建订单；' +
  '订单和成员数据需要持久化到 MySQL。'

function log(...args) {
  console.log('[clarification-ui-e2e]', ...args)
}

function fail(message) {
  throw new Error(message)
}

async function answerClarification(panel) {
  const form = panel.locator('.architect-clarification')
  await form.waitFor({ state: 'visible', timeout: 90000 })
  const groups = form.locator('fieldset.architect-question')
  const count = await groups.count()
  for (let index = 0; index < count; index += 1) {
    const group = groups.nth(index)
    const pills = group.locator('.choice-pills button')
    if ((await pills.count()) === 0) continue
    if ((await group.locator('.choice-pills button.is-selected').count()) === 0) {
      await pills.first().click()
    }
  }
  const areas = form.locator('label.architect-question:not(.architect-comment) textarea')
  const areaCount = await areas.count()
  for (let index = 0; index < areaCount; index += 1) {
    const area = areas.nth(index)
    const label = await area.locator('xpath=..').innerText()
    if (label.includes('数据实体')) {
      await area.fill('Order(id, title, amount, memberId, createdAt)；Member(id, name)')
    } else if (label.includes('业务动作') || label.includes('交互')) {
      await area.fill('成员登录 -> 查看订单列表 -> 新建订单并保存')
    } else {
      await area.fill(GOAL)
    }
  }
  await form.getByRole('button', { name: '提交回答并继续' }).click()
}

async function driveV0(page, panel) {
  for (let round = 0; round < 10; round += 1) {
    if (page.url().includes('/visual-canvas')) return
    const outcome = panel.locator('.architect-outcome', {
      hasText: 'v0 虚拟原型已生成',
    })
    if (await outcome.count()) {
      await page.waitForURL(/\/visual-canvas/, { timeout: 60000 })
      return
    }
    if ((await panel.locator('.architect-outcome.is-error').count()) > 0) {
      fail(`V0 Architect FAILED: ${(await panel.innerText()).slice(-1200)}`)
    }
    const form = panel.locator('.architect-clarification')
    if (await form.count()) {
      log('answer V0 clarification', round + 1)
      await answerClarification(panel)
      await page.waitForTimeout(1500)
      continue
    }
    await page.waitForTimeout(2000)
  }
  fail('V0 阶段 10 轮未进入虚拟画布')
}

async function waitContractReady(page, panel) {
  for (let round = 0; round < 10; round += 1) {
    const contract = panel.locator('.contract-viewer').first()
    if (await contract.isVisible().catch(() => false)) return
    if ((await panel.locator('.architect-outcome.is-error').count()) > 0) {
      fail(`BACKEND_BINDING FAILED: ${(await panel.innerText()).slice(-1200)}`)
    }
    const form = panel.locator('.architect-clarification')
    if (await form.count()) {
      log('answer backend-binding clarification', round + 1)
      await answerClarification(panel)
      await page.waitForTimeout(1500)
      continue
    }
    await page.waitForTimeout(2000)
  }
  fail('BACKEND_BINDING 契约 10 轮未就绪')
}

async function cleanupSandbox(sandboxId) {
  if (!sandboxId) return
  try {
    await fetch(`${BFF}/api/v1/sandboxes/${encodeURIComponent(sandboxId)}`, {
      method: 'DELETE',
    })
  } catch {
    // 清理失败不影响结论
  }
}

async function main() {
  const browser = await chromium.launch({
    executablePath: CHROME,
    headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage'],
  })
  const context = await browser.newContext({ viewport: { width: 1600, height: 1000 } })
  const page = await context.newPage()
  page.on('response', async (response) => {
    if (!response.url().includes('/fullstack') || response.request().method() !== 'POST') {
      return
    }
    try {
      log('fullstack POST', response.status(), response.url())
    } catch {
      // 忽略
    }
  })
  let sandboxId = null
  try {
    log('open workspace')
    await page.goto(`${WEB}/workspace`, { waitUntil: 'domcontentloaded' })
    const demo = page.getByRole('button', { name: '一键体验（推荐）' })
    await demo.waitFor({ state: 'visible', timeout: 15000 }).catch(() => {})
    if (await demo.isVisible().catch(() => false)) await demo.click()
    await page.locator('.project-switcher-button').waitFor({ timeout: 60000 })

    log('create blank project + mock provider')
    await page.locator('.tab-new').click()
    await page
      .locator('.new-project-dialog')
      .getByRole('button', { name: '从零开始' })
      .click()
    await page.locator('.workspace-tab').nth(1).waitFor({ timeout: 30000 })
    const active = page.locator('.tab-window.is-active')
    await active.locator('.model-picker select').selectOption('mock')
    const startButton = active.locator('.canvas-start-button')
    await startButton.waitFor({ state: 'visible', timeout: 60000 })

    log('start Architect conversation')
    await startButton.click()
    const panel = page.locator('.tab-window.is-active .architect-panel')
    await panel.waitFor({ state: 'visible', timeout: 30000 })
    await panel.locator('[data-architect-goal]').fill(GOAL)
    await panel
      .locator('[data-architect-quality-tier] input[value="L2_STANDARD"]')
      .check({ force: true })
    await panel.locator('[data-architect-start]').click()
    // 方案侦察：E2E 不引入外部复用方案，直接自研。
    const skipSolution = panel.locator('[data-architect-solution-skip]')
    await skipSolution.waitFor({ state: 'visible', timeout: 60000 })
    await skipSolution.click()

    log('drive V0 clarifications')
    await driveV0(page, panel)

    log('freeze virtual canvas')
    const nodes = page.locator('.vc-node')
    await nodes.first().waitFor({ state: 'visible', timeout: 60000 })
    const nodeCount = await nodes.count()
    if (nodeCount < 3) fail(`V0 虚拟树节点过少: ${nodeCount}`)
    await page
      .getByRole('button', { name: /确认视觉，进入业务审查/ })
      .click()
    await page.waitForURL(/\/workspace/, { timeout: 60000 })

    log('backend binding review')
    await panel.waitFor({ state: 'visible', timeout: 30000 })
    await page.waitForTimeout(800)
    if ((await page.locator('body').innerText()).includes('冻结界面已丢失')) {
      fail('BACKEND_BINDING 命中了“冻结界面已丢失”守卫')
    }
    await answerClarification(panel)
    await waitContractReady(page, panel)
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

    log('run visual codegen (expected CODE failure)')
    const generate = panel.locator('[data-visual-codegen-generate]')
    await generate.waitFor({ state: 'visible', timeout: 30000 })
    await generate.click()

    const dialog = panel.locator('[data-contract-clarification]')
    await dialog.waitFor({ state: 'visible', timeout: 180000 })
    if ((await dialog.getAttribute('data-failure-kind')) !== 'CODE') {
      fail(`预期 CODE 澄清，实际 ${await dialog.getAttribute('data-failure-kind')}`)
    }
    const text = await dialog.innerText()
    for (const expected of [
      '生成失败，需要补充信息',
      '在同一 Run 内继续修复',
      '具体错误',
      '提交并继续修复',
    ]) {
      if (!text.includes(expected)) fail(`澄清弹窗缺少文案: ${expected}`)
    }
    if (text.includes('契约需要重新澄清')) {
      fail('CODE 失败弹窗误用了 CONTRACT 文案')
    }
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, 'fullstack-clarification-code.png'),
      fullPage: true,
    })
    log('CODE clarification modal OK')

    log('submit clarification and wait for same-run resume')
    await dialog
      .locator('.architect-revision textarea')
      .fill('保留最小可运行闭环，修复后在同一 Run 内继续生成')
    await dialog.getByRole('button', { name: '提交并继续修复' }).click()
    await dialog.waitFor({ state: 'hidden', timeout: 30000 })
    await panel
      .locator('[data-visual-codegen-status="SUCCEEDED"]')
      .waitFor({ timeout: 300000 })
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, 'fullstack-clarification-resumed.png'),
      fullPage: true,
    })
    log('resume SUCCEEDED')

    sandboxId = await active
      .locator('.runtime-panel')
      .getAttribute('data-sandbox-id')
      .catch(() => null)
    log('PASS', { nodeCount, sandboxId })
  } finally {
    await cleanupSandbox(sandboxId)
    await browser.close()
  }
}

main().catch((error) => {
  console.error('[clarification-ui-e2e] FAIL', error?.stack || error)
  process.exit(1)
})
