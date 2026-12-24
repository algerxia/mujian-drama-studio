import { chromium } from 'playwright-core'

const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const page = context.pages().find((p) => p.url().includes('weread.qq.com')) || await context.newPage()
const info = await page.evaluate(() => {
  const els = [...document.querySelectorAll('.readerChapterContent, .readerChapterContent_container, .preRenderContent, .readerTopBar_title, .readerTopBar_avatar, .horizontalReaderCoverPage, .reader_flyleaf_container')]
  return els.map((e) => ({
    cls: e.className,
    textLen: (e.textContent || '').length,
    innerLen: (e.innerText || '').length,
    textStart: (e.textContent || '').slice(0, 300),
    innerStart: (e.innerText || '').slice(0, 300),
    rect: e.getBoundingClientRect().toJSON(),
    display: getComputedStyle(e).display,
    visibility: getComputedStyle(e).visibility,
    opacity: getComputedStyle(e).opacity,
  }))
})
console.log(JSON.stringify(info, null, 2).slice(0, 6000))
const texts = await page.evaluate(() => {
  const all = [...document.querySelectorAll('*')]
  const withContent = all.filter((e) => (e.textContent || '').includes('《故事》论述的是原理')).map((e) => ({ tag: e.tagName, cls: e.className, len: (e.textContent || '').length }))
  return withContent.slice(-20)
})
console.log('elements containing known text', JSON.stringify(texts, null, 2))
process.exit(0)
