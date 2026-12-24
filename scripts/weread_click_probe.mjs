import { chromium } from 'playwright-core'

const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const page = context.pages().find((p) => p.url().includes('weread.qq.com')) || await context.newPage()
console.log('start', await page.title(), page.url())
const cdp = await context.newCDPSession(page)
await cdp.send('Network.enable')
const reqs = []
cdp.on('Network.requestWillBeSent', (e) => {
  if (e.request.url.includes('/web/book/chapter/')) reqs.push({ url: e.request.url, r: (e.request.postData || '').match(/"r":(\d+)/)?.[1] })
})
const titleEl = page.locator('.readerChapterContent h1, .readerChapterContent h2, .readerChapterContent h3').first()
for (let i = 0; i < 8; i++) {
  const next = page.getByText('下一页', { exact: false }).first()
  const visible = await next.isVisible().catch(() => false)
  console.log('step', i, 'title', await page.title(), 'url', page.url(), 'nextVisible', visible)
  if (!visible) break
  const before = reqs.length
  await next.click({ timeout: 5000 }).catch((e) => console.log('click err', e.message))
  await page.waitForTimeout(1200)
  console.log('  new chapter requests', reqs.slice(before))
  const heading = await page.locator('.readerChapterContent h1, .readerChapterContent h2, .readerChapterContent h3').first().innerText().catch(() => '')
  console.log('  heading', heading.slice(0, 80))
}
console.log('title now', await page.title(), 'url', page.url())
process.exit(0)
