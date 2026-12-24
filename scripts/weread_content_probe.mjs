import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const page = await context.newPage()
const reqs = []
const resps = []
page.on('request', (r) => {
  const u = r.url()
  if (/\/web\/book\/read|\/web\/book\/chapter|\/web\/book\/info|\/web\/book\/|chapter/i.test(u)) reqs.push({ method: r.method(), url: u, post: (r.postData() || '').slice(0, 500) })
})
page.on('response', async (r) => {
  const u = r.url()
  if (/\/web\/book\/read|\/web\/book\/chapter|\/web\/book\/info|\/web\/book\//i.test(u)) {
    resps.push({ status: r.status(), url: u, ct: r.headers()['content-type'] || '' })
  }
})
const url = 'https://weread.qq.com/web/reader/0473270058addd047f1f76akc20321001cc20ad4d76f5ae'
await page.goto(url, { waitUntil: 'networkidle', timeout: 60000 }).catch((e) => console.log('goto err', e.message))
await page.waitForTimeout(5000)
const dom = await page.evaluate(() => {
  const all = [...document.querySelectorAll('*')]
  const shadowHosts = all.filter((e) => e.shadowRoot)
  const canvases = [...document.querySelectorAll('canvas')].map((c) => ({ w: c.width, h: c.height, cls: c.className, rect: c.getBoundingClientRect().toJSON() }))
  const textHits = all.filter((e) => (e.textContent || '').includes('《故事》论述的是原理')).length
  return {
    canvases: canvases.slice(0, 20),
    shadowHosts: shadowHosts.map((e) => ({ tag: e.tagName, cls: e.className })).slice(0, 30),
    textHits,
    bodyTextLen: document.body.innerText.length,
    readerText: (document.querySelector('.readerChapterContent')?.innerText || '').slice(0, 300),
    scripts: [...document.scripts].map((s) => s.src).filter(Boolean).slice(0, 20),
  }
})
console.log('DOM', JSON.stringify(dom, null, 2))
console.log('REQS', JSON.stringify(reqs, null, 2).slice(0, 5000))
console.log('RESPS', JSON.stringify(resps, null, 2).slice(0, 5000))
await page.screenshot({ path: path.join(root, 'data', 'review', 'weread', 'reader_after_login.png'), fullPage: false })
console.log('screenshot saved', path.join(root, 'data', 'review', 'weread', 'reader_after_login.png'))
process.exit(0)
