import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const url = 'https://weread.qq.com/web/reader/04c32e00813ab75e0g01180fkecc32f3013eccbc87e4b62e'
const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const page = await context.newPage()
const responses = []
page.on('response', async (r) => {
  if (/\/web\/book\/chapterInfos|\/web\/book\/info|\/web\/book\/readInfo|\/web\/book\/chapter\/e_0/.test(r.url())) {
    try { responses.push({ url: r.url(), text: (await r.text()).slice(0, 500) }) } catch {}
  }
})
await page.goto(url, { waitUntil: 'networkidle', timeout: 60000 }).catch((e) => console.log('goto err', e.message))
await page.waitForTimeout(4000)
console.log('TITLE', await page.title())
console.log('URL', page.url())
const body = await page.locator('body').innerText().catch(() => '')
console.log('BODY', body.length, body.slice(0, 600))
const cookies = await context.cookies('https://weread.qq.com')
console.log('COOKIES', cookies.map((c) => `${c.name}:${(c.value || '').length}`).join(','))
fs.mkdirSync(path.join(root, 'data/review/weread2'), { recursive: true })
fs.writeFileSync(path.join(root, 'data/review/weread2/page.html'), await page.content(), 'utf-8')
console.log('RESP', JSON.stringify(responses).slice(0, 4000))
process.exit(0)
