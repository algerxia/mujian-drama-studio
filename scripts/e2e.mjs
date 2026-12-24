import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'

const base = process.env.APP_URL || 'http://127.0.0.1:4173'
const outDir = path.resolve('.screenshots')
fs.mkdirSync(outDir, { recursive: true })

const browser = await chromium.launch({
  executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  headless: true,
})

const context = await browser.newContext({ viewport: { width: 1440, height: 1100 } })
const page = await context.newPage()
const errors = []
page.on('console', (message) => {
  if (message.type() === 'error') errors.push(message.text())
})
page.on('pageerror', (error) => errors.push(`PAGEERROR: ${error.message}`))

function assert(condition, label) {
  if (!condition) throw new Error(`FAIL: ${label}`)
  console.log(`PASS: ${label}`)
}

await page.goto(`${base}/#/projects`, { waitUntil: 'networkidle' })
await page.waitForTimeout(600)
assert(await page.getByText('把三分钟的悬念').isVisible(), 'dashboard hero renders')

await page.getByRole('button', { name: /开始一个新故事/ }).click()
await page.waitForTimeout(300)
assert(await page.getByText('把一句话，变成一部短剧').isVisible(), 'create modal opens')
await page.getByPlaceholder('例如：长夜将明').fill('雾港来信')
await page.getByPlaceholder(/一桩灭门旧案/).fill('一名失忆的潜水员在沉船里发现了一封写给自己的遗书，而落款日期是明天。')
await page.locator('.select-chip', { hasText: '悬疑' }).click()
await page.locator('.select-chip', { hasText: '都市' }).click()
await page.screenshot({ path: path.join(outDir, 'create-modal.png'), fullPage: false })
await page.getByRole('button', { name: /创建并进入创作台/ }).click()
await page.waitForTimeout(700)
assert((await page.locator('.studio-header h1').innerText()) === '雾港来信', 'new project opens')
await page.screenshot({ path: path.join(outDir, 'new-project.png'), fullPage: true })

await page.getByRole('button', { name: /剧本/ }).first().click()
await page.waitForTimeout(500)
assert(await page.locator('.script-paper').isVisible(), 'script paper renders for new project')
await page.getByRole('button', { name: /新增场景/ }).click()
await page.waitForTimeout(400)
assert((await page.locator('.scene-nav-item').count()) === 2, 'new scene added from script tab')

await page.locator('.topbar .btn-ai').click()
await page.waitForTimeout(300)
assert(await page.locator('.ai-drawer').isVisible(), 'AI assistant opens')
await page.locator('.ai-quick-card', { hasText: '完善故事梗概' }).click()
await page.waitForSelector('.ai-apply', { timeout: 4000 })
await page.waitForTimeout(200)
await page.screenshot({ path: path.join(outDir, 'ai-result.png'), fullPage: false })
await page.locator('.ai-apply').first().click()
await page.waitForTimeout(300)
assert(await page.locator('.toast-copy strong', { hasText: '已写入项目' }).isVisible(), 'AI result applies')
await page.locator('.ai-head .icon-btn').click()

await page.keyboard.press('Control+k')
await page.waitForTimeout(300)
assert(await page.locator('.command-panel').isVisible(), 'command palette opens')
await page.locator('.command-input-row input').fill('沈知微')
await page.waitForTimeout(300)
assert((await page.locator('.command-item').count()) >= 1, 'command palette finds character')
await page.screenshot({ path: path.join(outDir, 'command-palette.png'), fullPage: false })
await page.keyboard.press('Escape')

await page.goto(`${base}/#/settings`, { waitUntil: 'networkidle' })
await page.waitForTimeout(400)
await page.screenshot({ path: path.join(outDir, 'settings.png'), fullPage: true })
await page.locator('.accent-option', { hasText: '青瓷' }).click()
await page.waitForTimeout(300)
const accent = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--accent').trim())
assert(accent.toLowerCase() === '#7fc1b4', 'accent setting applies')

const stored = await page.evaluate(() => {
  const raw = localStorage.getItem('mujian-studio-v1')
  return raw ? JSON.parse(raw) : null
})
assert(stored?.projects?.some((project) => project.title === '雾港来信'), 'new project persisted')
assert(stored?.settings?.accent === 'teal', 'settings persisted')

await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(500)
assert(await page.getByText('雾港来信').first().isVisible(), 'project survives reload')

const mobile = await browser.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 })
await mobile.goto(`${base}/#/projects`, { waitUntil: 'networkidle' })
await mobile.waitForTimeout(600)
await mobile.screenshot({ path: path.join(outDir, 'mobile-dashboard.png'), fullPage: true })
const overflow = await mobile.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
assert(overflow <= 0, 'mobile has no horizontal overflow')
await mobile.goto(`${base}/#/project/p-changye/script`, { waitUntil: 'networkidle' })
await mobile.waitForTimeout(600)
await mobile.screenshot({ path: path.join(outDir, 'mobile-script.png'), fullPage: true })
const overflowScript = await mobile.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
assert(overflowScript <= 0, 'mobile script has no horizontal overflow')

console.log('CONSOLE ERRORS:', errors.length ? errors : 'none')
if (errors.length) process.exitCode = 1
await browser.close()
