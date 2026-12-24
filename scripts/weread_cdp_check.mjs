import { chromium } from 'playwright-core'

const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const pages = context.pages()
console.log('pages', pages.length)
for (const p of pages) console.log('PAGE', p.url(), '|', (await p.title().catch(() => '')).slice(0, 80))
const page = pages.find((p) => p.url().includes('weread.qq.com')) || pages[0]
const body = await page.locator('body').innerText().catch(() => '')
console.log('BODY chars', body.length)
console.log(body.slice(0, 1200))
const cdp = await context.newCDPSession(page)
const all = await cdp.send('Network.getAllCookies')
console.log('COOKIE', all.cookies.filter((c) => c.domain.includes('weread')).map((c) => `${c.name}(len=${(c.value || '').length},session=${c.session})`).join(', '))
const storage = await page.evaluate(() => {
  const ls = {}
  for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); ls[k] = localStorage.getItem(k); }
  return { href: location.href, keys: Object.keys(ls), ls: Object.fromEntries(Object.entries(ls).map(([k, v]) => [k, String(v).slice(0, 200)])), cookie: document.cookie }
}).catch((e) => ({ error: String(e) }))
console.log(JSON.stringify(storage, null, 2).slice(0, 4000))
process.exit(0)
