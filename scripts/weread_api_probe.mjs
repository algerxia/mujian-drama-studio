import { chromium } from 'playwright-core'

const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const page = context.pages().find((p) => p.url().includes('weread.qq.com')) || await context.newPage()
const result = await page.evaluate(async () => {
  const out = {}
  async function grab(name, url, options) {
    try {
      const r = await fetch(url, options)
      const t = await r.text()
      out[name] = { status: r.status, ct: r.headers.get('content-type'), len: t.length, text: t.slice(0, 1500) }
    } catch (e) { out[name] = { error: String(e) } }
  }
  await grab('chapterInfos_get', '/web/book/chapterInfos?bookIds=568797&synckeys=0')
  await grab('chapterInfo_get', '/web/book/chapterinfo?bookId=568797')
  await grab('chapterInfos_post', '/web/book/chapterInfos', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ bookIds: ['568797'], synckeys: [0] }) })
  await grab('chapterInfo_post', '/web/book/chapterinfo', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ bookId: '568797' }) })
  await grab('book_info', '/web/book/info?bookId=568797')
  await grab('e4_post_empty', '/web/book/chapter/e_4', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
  return out
})
console.log(JSON.stringify(result, null, 2).slice(0, 12000))
process.exit(0)
