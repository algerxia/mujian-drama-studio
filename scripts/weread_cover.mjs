import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const outDir = path.join(root, 'data', 'review', 'weread', 'book')
fs.mkdirSync(outDir, { recursive: true })
const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const infoRes = await context.request.get('https://weread.qq.com/web/book/info?bookId=568797')
const info = await infoRes.json()
fs.writeFileSync(path.join(outDir, 'book_info.json'), JSON.stringify(info, null, 2), 'utf-8')
console.log('book info', info.title, info.author, 'cover', info.cover)
if (info.cover) {
  const r = await context.request.get(info.cover)
  console.log('cover', r.status(), r.headers()['content-type'], r.headers()['content-length'])
  if (r.ok()) fs.writeFileSync(path.join(outDir, 'cover.jpg'), await r.body())
}
process.exit(0)
