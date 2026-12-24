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
await page.getByRole('button', { name: /素材库/ }).first().click()
await page.waitForTimeout(2000)
console.log('backfill button:', await page.getByRole('button', { name: /从小说提取样貌/ }).count())
await page.locator('.asset-filter .tab-btn', { hasText: '角色' }).first().click()
await page.waitForTimeout(1000)
const cards = page.locator('.asset-card')
console.log('character cards:', await cards.count())
for (let i = 0; i < await cards.count(); i++) {
  const card = cards.nth(i)
  const name = (await card.locator('.asset-name').innerText()).trim()
  console.log('card', i, name, (await card.locator('.look-text').allTextContents()).map((x) => x.slice(0, 60)))
  if (name === '顾砚舟') {
    await card.locator('.btn', { hasText: '查看' }).first().click()
    await page.waitForTimeout(700)
    await page.screenshot({ path: path.join(outDir, 'asset-appearance-modal.png') })
    console.log('modal look blocks:', await page.locator('.look-detail-block').count())
    console.log('modal fields:', await page.locator('.look-field').count())
    console.log('modal evidence:', await page.locator('.look-quote').innerText())
    break
  }
}
console.log('errors:', errors.length)
errors.slice(0, 5).forEach((e) => console.log('-', e))
await browser.close()
