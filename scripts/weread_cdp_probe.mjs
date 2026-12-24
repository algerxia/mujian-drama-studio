import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const outDir = path.join(root, 'data', 'review', 'weread')
fs.mkdirSync(outDir, { recursive: true })
const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const contexts = browser.contexts()
console.log('contexts', contexts.length)
const context = contexts[0]
const pages = context.pages()
console.log('pages', pages.length)
for (const p of pages.slice(0, 20)) console.log('PAGE', p.url())
const page = await context.newPage()
const url = 'https://weread.qq.com/web/reader/0473270058addd047f1f76akc20321001cc20ad4d76f5ae'
const resp = await page.goto(url, { waitUntil: 'networkidle', timeout: 60000 }).catch((e) => { console.log('goto error', e.message); return null })
console.log('status', resp && resp.status(), 'title', await page.title())
await page.waitForTimeout(3000)
const text = await page.locator('body').innerText().catch(() => '')
console.log('body chars', text.length)
console.log(text.slice(0, 2500))
console.log('has login', text.includes('登录'))
const cookies = await context.cookies('https://weread.qq.com')
console.log('weread cookies', cookies.map((c) => `${c.name}(len=${(c.value || '').length})`).join(', '))
fs.writeFileSync(path.join(outDir, 'page.html'), await page.content(), 'utf-8')
fs.writeFileSync(path.join(outDir, 'body.txt'), text, 'utf-8')
