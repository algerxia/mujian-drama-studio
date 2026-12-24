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
const context = await browser.newContext({ viewport: { width: 1440, height: 1100 }, acceptDownloads: true })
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

await page.goto(`${base}/#/project/p-changye/overview`, { waitUntil: 'networkidle' })
await page.waitForTimeout(500)

// Project settings modal
await page.getByRole('button', { name: /项目设置/ }).click()
await page.waitForTimeout(200)
assert(await page.getByText('调整项目的基本信息、规格与封面色调。').isVisible(), 'project settings opens')
await page.getByRole('button', { name: '保存设置' }).click()
await page.waitForTimeout(250)
assert(await page.locator('.toast-copy strong', { hasText: '项目设置已保存' }).isVisible(), 'project settings saves')

// Character create
await page.goto(`${base}/#/project/p-changye/characters`, { waitUntil: 'networkidle' })
await page.waitForTimeout(350)
const beforeCharacters = await page.locator('.character-card').count()
await page.getByRole('button', { name: /新建角色/ }).first().click()
await page.waitForTimeout(200)
await page.getByPlaceholder('角色姓名').fill('程野')
await page.getByPlaceholder('例如 雾城法医').fill('租界探长')
await page.getByRole('button', { name: '加入角色库' }).click()
await page.waitForTimeout(350)
const afterCharacters = await page.locator('.character-card').count()
assert(afterCharacters === beforeCharacters + 1, 'character can be added')
assert(await page.getByText('程野').first().isVisible(), 'new character card renders')

// Episode create
await page.goto(`${base}/#/project/p-changye/episodes`, { waitUntil: 'networkidle' })
await page.waitForTimeout(350)
const beforeEpisodes = await page.locator('.episode-row').count()
await page.locator('.tab-head-actions .btn-primary').click()
await page.waitForTimeout(200)
await page.locator('.episode-form .input-title').fill('灯下黑')
await page.locator('.episode-form textarea').first().fill('沈知微在停电的档案室里，发现一份被替换的验尸记录。')
await page.getByRole('button', { name: '加入分集' }).click()
await page.waitForTimeout(350)
const afterEpisodes = await page.locator('.episode-row').count()
assert(afterEpisodes === beforeEpisodes + 1, 'episode can be added')

// Storyboard create
await page.goto(`${base}/#/project/p-changye/storyboard`, { waitUntil: 'networkidle' })
await page.waitForTimeout(350)
const beforeShots = await page.locator('.shot-card').count()
await page.getByRole('button', { name: /新增镜头/ }).click()
await page.waitForTimeout(200)
await page.getByPlaceholder(/画面里有什么/).fill('雨夜长街，沈知微独自站在军车灯前，伞沿滴水。')
await page.getByRole('button', { name: '加入分镜板' }).click()
await page.waitForTimeout(350)
const afterShots = await page.locator('.shot-card').count()
assert(afterShots === beforeShots + 1, 'shot can be added')
await page.screenshot({ path: path.join(outDir, 'storyboard-updated.png'), fullPage: true })

// Export download
await page.locator('.studio-title-actions .btn-outline').click()
await page.waitForTimeout(200)
assert(await page.getByText('把故事带出幕间').isVisible(), 'export modal opens')
const downloadPromise = page.waitForEvent('download')
await page.locator('.export-card', { hasText: '完整项目文档' }).click()
const download = await downloadPromise
assert(download.suggestedFilename().endsWith('.md'), 'markdown export downloads')

// Template flow
await page.goto(`${base}/#/templates`, { waitUntil: 'networkidle' })
await page.waitForTimeout(350)
await page.locator('.template-card').first().getByRole('button', { name: /使用此模板/ }).click()
await page.waitForTimeout(250)
const templateTitle = await page.getByPlaceholder('例如：长夜将明').inputValue()
assert(templateTitle.length > 0, 'template pre-fills create form')
await page.getByRole('button', { name: '取消' }).click()

console.log('CONSOLE ERRORS:', errors.length ? errors : 'none')
if (errors.length) process.exitCode = 1
await browser.close()
