import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const page = context.pages().find((p) => p.url().includes('weread.qq.com')) || await context.newPage()
page.on('console', (m) => { if (m.type() === 'error') console.log('CONSOLE', m.text().slice(0, 200)) })
await page.reload({ waitUntil: 'networkidle', timeout: 60000 }).catch((e) => console.log('reload err', e.message))
await page.waitForTimeout(5000)
const text = await page.locator('body').innerText().catch(() => '')
console.log('BODY chars', text.length)
console.log(text.slice(0, 3000))
const info = await page.evaluate(() => {
  const sel = ['.readerChapterContent', '.reader_content', '.wr_reader', '.readerContent', '.chapterContent', '#reader', '[class*=reader]']
  const counts = Object.fromEntries(sel.map((s) => [s, document.querySelectorAll(s).length]))
  return {
    href: location.href,
    ready: document.readyState,
    counts,
    iframes: [...document.querySelectorAll('iframe')].map((f) => f.src),
    classes: [...document.querySelectorAll('[class]')].map((e) => e.className).filter((c) => typeof c === 'string' && /reader|chapter|content/i.test(c)).slice(0, 80),
    bodyChildren: [...document.body.children].map((e) => `${e.tagName}.${e.className}`).slice(0, 40),
    htmlLen: document.documentElement.outerHTML.length,
  }
})
console.log(JSON.stringify(info, null, 2))
fs.writeFileSync(path.join(root, 'data', 'review', 'weread', 'page_after_login.html'), await page.content(), 'utf-8')
fs.writeFileSync(path.join(root, 'data', 'review', 'weread', 'body_after_login.txt'), text, 'utf-8')
process.exit(0)
