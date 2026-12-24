import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const novelId = fs.readFileSync(path.join(root, 'data', 'last_novel_id.txt'), 'utf8').trim()
const projectId = fs.readFileSync(path.join(root, 'data', 'last_project_id.txt'), 'utf8').trim()
const outDir = path.join(root, 'data', 'screenshots')
fs.mkdirSync(outDir, { recursive: true })

const browser = await chromium.launch({
  executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  headless: true,
})
const page = await browser.newPage({ viewport: { width: 1440, height: 950 } })
const errors = []
page.on('console', (msg) => {
  if (msg.type() === 'error') errors.push(`console: ${msg.text()}`)
})
page.on('pageerror', (err) => errors.push(`pageerror: ${err.message}`))

const shots = [
  ['dashboard', `http://127.0.0.1:8088/#/dashboard`],
  ['novels', `http://127.0.0.1:8088/#/novels`],
  ['novel', `http://127.0.0.1:8088/#/novel/${novelId}`],
  ['studio', `http://127.0.0.1:8088/#/studio/${projectId}`],
  ['jobs', `http://127.0.0.1:8088/#/jobs`],
  ['settings', `http://127.0.0.1:8088/#/settings`],
]

for (const [name, url] of shots) {
  await page.goto(url, { waitUntil: 'networkidle', timeout: 30000 }).catch(() => {})
  await page.waitForTimeout(1800)
  await page.screenshot({ path: path.join(outDir, `${name}.png`), fullPage: false })
  const h1 = await page.locator('h1').first().textContent().catch(() => '')
  console.log(name, '=>', (h1 || '').trim())
}

// 世界页面：人物/图谱/检索
await page.goto(`http://127.0.0.1:8088/#/novel/${novelId}`, { waitUntil: 'networkidle' }).catch(() => {})
await page.getByRole('button', { name: /人物/ }).first().click().catch(() => {})
await page.waitForTimeout(800)
await page.locator('.entity-card').first().click().catch(() => {})
await page.waitForTimeout(1200)
await page.screenshot({ path: path.join(outDir, 'novel-characters.png') })
await page.getByRole('button', { name: /关系图谱/ }).first().click().catch(() => {})
await page.waitForTimeout(2500)
await page.screenshot({ path: path.join(outDir, 'novel-graph.png') })
await page.getByRole('button', { name: /知识检索/ }).first().click().catch(() => {})
await page.waitForTimeout(500)
await page.locator('input.input').first().fill('沈知微').catch(() => {})
await page.getByRole('button', { name: /搜索/ }).first().click().catch(() => {})
await page.waitForTimeout(2000)
await page.screenshot({ path: path.join(outDir, 'novel-search.png') })
const searchCount = await page.locator('.search-result').count()
console.log('search results:', searchCount)

// 制作台：分镜、成片
await page.goto(`http://127.0.0.1:8088/#/studio/${projectId}`, { waitUntil: 'networkidle' }).catch(() => {})
await page.waitForTimeout(1500)
await page.getByRole('button', { name: /分镜与镜头/ }).first().click().catch(() => {})
await page.waitForTimeout(1500)
await page.screenshot({ path: path.join(outDir, 'studio-storyboard.png') })
const shotsCount = await page.locator('.shot-card').count()
console.log('shot cards:', shotsCount)
await page.getByRole('button', { name: /成片制作/ }).first().click().catch(() => {})
await page.waitForTimeout(1500)
await page.screenshot({ path: path.join(outDir, 'studio-render.png') })
const videoSrc = await page.locator('video.final-video').getAttribute('src').catch(() => null)
console.log('final video src:', videoSrc)

console.log('ERRORS:', errors.length)
errors.slice(0, 20).forEach((e) => console.log(' -', e))
await browser.close()
