import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const page = context.pages().find((p) => p.url().includes('weread.qq.com')) || await context.newPage()
// If page was closed or at login modal, ensure it shows login
const text = await page.locator('body').innerText().catch(() => '')
console.log('before', text.slice(0, 300))
const retry = page.getByText('点击重试', { exact: false }).first()
if (await retry.count()) {
  console.log('clicking retry')
  await retry.click({ timeout: 5000 }).catch((e) => console.log('retry click err', e.message))
  await page.waitForTimeout(4000)
}
const after = await page.locator('body').innerText().catch(() => '')
console.log('after', after.slice(0, 500))
const outDir = path.join(root, 'data', 'review')
fs.mkdirSync(outDir, { recursive: true })
await page.screenshot({ path: path.join(outDir, 'weread_login.png'), fullPage: false })
console.log('screenshot saved')
process.exit(0)
