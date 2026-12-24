import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const outDir = path.join(root, 'data', 'screenshots')
fs.mkdirSync(outDir, { recursive: true })
const browser = await chromium.launch({
  executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  headless: true,
})
const page = await browser.newPage({ viewport: { width: 1440, height: 980 } })
const errors = []
page.on('console', (msg) => {
  if (msg.type() === 'error') errors.push(`console: ${msg.text()}`)
})
page.on('pageerror', (err) => errors.push(`pageerror: ${err.message}`))

await page.goto('http://127.0.0.1:8088/#/novelgen', { waitUntil: 'networkidle', timeout: 40000 }).catch(() => {})
await page.waitForTimeout(2500)
await page.screenshot({ path: path.join(outDir, 'novelgen.png'), fullPage: true })
console.log('novelgen', {
  title: await page.locator('h1').first().innerText().catch(() => ''),
  sourceItems: await page.locator('.source-item').count(),
  buttons: await page.locator('button').allInnerTexts().catch(() => []),
})

await page.goto('http://127.0.0.1:8088/#/skills', { waitUntil: 'networkidle', timeout: 40000 }).catch(() => {})
await page.waitForTimeout(2500)
console.log('skills story cards', await page.locator('.skill-card').count())
await page.getByRole('button', { name: /长篇小说技能/ }).click().catch(() => {})
await page.waitForTimeout(1200)
console.log('skills novel cards', await page.locator('.skill-card').count())
console.log('skills labels', await page.locator('.skill-category').allInnerTexts().catch(() => []))
await page.screenshot({ path: path.join(outDir, 'skills-novel.png'), fullPage: true })
console.log('ERRORS', errors)
await browser.close()
