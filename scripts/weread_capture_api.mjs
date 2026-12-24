import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const outDir = path.join(root, 'data', 'review', 'weread', 'api')
fs.mkdirSync(outDir, { recursive: true })
const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const page = await context.newPage()
const pending = []
page.on('response', (r) => {
  const u = r.url()
  if (/\/web\/book\/chapter|\/web\/book\/read|\/web\/book\/info|\/web\/book\/chapterInfos|\/web\/book\/bookmarklist/i.test(u)) {
    pending.push((async () => {
      try {
        const ct = r.headers()['content-type'] || ''
        if (ct.includes('json') || ct.includes('text/plain')) {
          const body = await r.text()
          const safe = u.replace(/[^a-zA-Z0-9]+/g, '_').slice(0, 120)
          fs.writeFileSync(path.join(outDir, safe + '.txt'), body, 'utf-8')
          console.log('RESP', r.status(), ct, body.length, u)
          console.log('BODY_START', body.slice(0, 800))
        }
      } catch (e) { console.log('body err', e.message) }
    })())
  }
})
const url = 'https://weread.qq.com/web/reader/0473270058addd047f1f76akc20321001cc20ad4d76f5ae'
await page.goto(url, { waitUntil: 'networkidle', timeout: 60000 }).catch((e) => console.log('goto err', e.message))
await page.waitForTimeout(6000)
await Promise.all(pending)
await page.close()
process.exit(0)
