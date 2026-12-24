import { chromium } from 'playwright-core'

const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const pages = context.pages()
const page = pages.find((p) => p.url().includes('weread.qq.com')) || pages[0]
console.log('pages', pages.length, 'url', page.url())
// find next-page controls
const nexts = page.getByText('下一页', { exact: false })
console.log('next count', await nexts.count())
for (let i = 0; i < await nexts.count(); i++) {
  const el = nexts.nth(i)
  console.log('NEXT', i, await el.evaluate((e) => ({ tag: e.tagName, cls: e.className, id: e.id, vis: !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length) })).catch(() => null))
}
const reqs = []
const resps = []
page.on('request', (r) => { if (r.url().includes('/web/book/chapter/')) reqs.push(r.url()) })
page.on('response', async (r) => { if (r.url().includes('/web/book/chapter/')) { let len = 0; try { len = (await r.text()).length } catch {} resps.push([r.status(), r.url(), len]) } })
const before = await page.evaluate(() => ({ url: location.href, top: document.querySelector('.readerTopBar_title')?.innerText, chapterText: (document.querySelector('.readerChapterContent')?.style || '') }))
console.log('before', JSON.stringify(before))
// click the visible next button at bottom/right
const visible = []
for (let i = 0; i < await nexts.count(); i++) {
  if (await nexts.nth(i).isVisible().catch(() => false)) visible.push(nexts.nth(i))
}
console.log('visible next', visible.length)
if (visible.length) {
  await visible[visible.length - 1].click().catch((e) => console.log('click err', e.message))
  await page.waitForTimeout(4000)
}
console.log('REQS', JSON.stringify(reqs))
console.log('RESPS', JSON.stringify(resps))
process.exit(0)
