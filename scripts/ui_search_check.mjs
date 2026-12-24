import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const novelId = fs.readFileSync(path.join(root, 'data', 'last_novel_id.txt'), 'utf8').trim()
const browser = await chromium.launch({ executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 950 } })
page.on('console', (m) => console.log('console', m.type(), m.text()))
page.on('pageerror', (e) => console.log('pageerror', e.message))
await page.goto(`http://127.0.0.1:8088/#/novel/${novelId}`, { waitUntil: 'networkidle' })
await page.getByRole('button', { name: /知识检索/ }).click()
await page.waitForTimeout(500)
await page.locator('.search-row input').fill('沈知微')
await page.locator('.search-row input').press('Enter')
for (let i = 0; i < 12; i++) {
  await page.waitForTimeout(1000)
  const n = await page.locator('.search-result').count()
  const text = await page.locator('.tab-body').innerText().catch(() => '')
  console.log('t', i, 'results', n, text.slice(0, 160).replace(/\n/g, ' | '))
  if (n > 0) break
}
await page.screenshot({ path: path.join(root, 'data', 'screenshots', 'novel-search2.png') })
await browser.close()
