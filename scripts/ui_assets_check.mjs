import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const projectId = fs.readFileSync(path.join(root, 'data', 'last_project_id.txt'), 'utf8').trim()
const outDir = path.join(root, 'data', 'screenshots')
fs.mkdirSync(outDir, { recursive: true })
const browser = await chromium.launch({ executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
const errors = []
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()) })
page.on('pageerror', (e) => errors.push(e.message))
await page.goto(`http://127.0.0.1:8088/#/studio/${projectId}`, { waitUntil: 'networkidle', timeout: 40000 }).catch(() => {})
await page.waitForTimeout(1500)
const tab = page.getByRole('button', { name: /素材库/ }).first()
console.log('assets tab found:', await tab.count())
await tab.click()
await page.waitForTimeout(2500)
await page.screenshot({ path: path.join(outDir, 'assets-library.png') })
console.log('asset cards:', await page.locator('.asset-card').count())
console.log('filters:', await page.locator('.asset-filter .tab-btn').allTextContents())
// click a character filter
await page.locator('.asset-filter .tab-btn', { hasText: '角色' }).first().click()
await page.waitForTimeout(1000)
await page.screenshot({ path: path.join(outDir, 'assets-characters.png') })
console.log('character cards:', await page.locator('.asset-card').count())
// click first card preview if image exists
const previewBtn = page.locator('.asset-card .btn', { hasText: /查看|重新生成/ }).first()
console.log('buttons:', await page.locator('.asset-card .btn').allTextContents())
console.log('errors:', errors.length)
errors.slice(0, 10).forEach((e) => console.log('-', e))
await browser.close()
