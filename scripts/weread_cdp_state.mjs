import { chromium } from 'playwright-core'

const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const pages = context.pages()
console.log('pages', pages.map((p) => p.url()))
const page = pages.find((p) => p.url().includes('weread.qq.com')) || pages[0]
const cdp = await context.newCDPSession(page)
const all = await cdp.send('Network.getAllCookies')
console.log('ALL COOKIES', all.cookies.length)
for (const c of all.cookies) {
  console.log(`${c.domain} | ${c.name} | len=${(c.value || '').length} | secure=${c.secure} | httpOnly=${c.httpOnly} | session=${c.session} | expires=${c.expires}`)
}
const state = await page.evaluate(() => {
  const ls = {}
  for (let i = 0; i < localStorage.length; i++) {
    const k = localStorage.key(i)
    ls[k] = localStorage.getItem(k)
  }
  const ss = {}
  for (let i = 0; i < sessionStorage.length; i++) {
    const k = sessionStorage.key(i)
    ss[k] = sessionStorage.getItem(k)
  }
  return {
    href: location.href,
    cookie: document.cookie,
    localStorageKeys: Object.keys(ls),
    sessionStorageKeys: Object.keys(ss),
    title: document.title,
    bodyStart: document.body ? document.body.innerText.slice(0, 500) : '',
  }
}).catch((e) => ({ error: String(e) }))
console.log(JSON.stringify(state, null, 2).slice(0, 5000))
