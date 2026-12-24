import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const url = 'https://github.com/finlater/weread.koplugin/releases/download/v1.7.1/weread.koplugin-v1.7.1.zip'
const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
console.log('requesting', url)
try {
  const r = await context.request.get(url, { timeout: 180000, failOnStatusCode: false })
  console.log('status', r.status(), 'headers', JSON.stringify(r.headers()).slice(0, 300))
  const buf = await r.body()
  console.log('bytes', buf.length)
  const out = path.join(root, 'data', 'review', 'weread', 'ref', 'weread.koplugin-v1.7.1.zip')
  fs.mkdirSync(path.dirname(out), { recursive: true })
  fs.writeFileSync(out, buf)
  console.log('saved', out)
} catch (e) {
  console.log('ERR', e.message)
}
process.exit(0)
