import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const outDir = path.join(root, 'data', 'review', 'weread2')
fs.mkdirSync(outDir, { recursive: true })
const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const bookId = '3300039361'
const r = await context.request.post('https://weread.qq.com/web/book/chapterInfos', {
  data: { bookIds: [bookId], synckeys: [0] },
  headers: { 'Content-Type': 'application/json' },
})
console.log('status', r.status(), r.headers()['content-type'])
const data = await r.json()
fs.writeFileSync(path.join(outDir, 'chapter_infos.json'), JSON.stringify(data, null, 2), 'utf-8')
const chapters = data.data?.[0]?.updated || []
console.log('chapters', chapters.length)
let total = 0
for (const c of chapters) {
  total += c.wordCount || 0
  console.log(c.chapterUid, c.chapterIdx, JSON.stringify(c.title), c.wordCount, c.tar ? 'tar' : '', (c.files || []).join(','))
}
console.log('total wordCount', total)
process.exit(0)
